
from mcp.server.transport_security import TransportSecuritySettings
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import List, Literal, Optional
from uuid import uuid4
import secrets

from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.mcp_server import mcp
from app.services.eta_service import calculate_eta
from app.auth import get_current_token
from app.profile_store import USER_PROFILES
from app.api.restaurant_routes import router as restaurant_router
from app.data_loader import load_restaurants, load_dishes
from app.chat_router import router as chat_router


# --------------------------------------------------
# 1. Load Dataset
# --------------------------------------------------

RESTAURANTS = load_restaurants()
DISHES = load_dishes()


# --------------------------------------------------
# 2. Application Data Stores
# --------------------------------------------------

CARTS = {}
ORDER_PREVIEWS = {}
ORDERS = {}

HIGH_VALUE_THRESHOLD = 2000

ORDER_STATUSES = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED"
]

ORDER_TIME_THRESHOLDS = [
    (0, "PLACED"),
    (10, "ACCEPTED"),
    (30, "PREPARING"),
    (60, "OUT_FOR_DELIVERY"),
    (100, "DELIVERED")
]


# --------------------------------------------------
# 3. MCP Server Configuration
# --------------------------------------------------

# Configure MCP before creating its ASGI application.



mcp.settings.streamable_http_path = "/"

mcp_app = mcp.streamable_http_app(
    transport_security=TransportSecuritySettings(
        allowed_hosts=[
            "twiggy-genie-a493.onrender.com",
            "twiggy-genie-a493.onrender.com:*",
        ]
    )
)


# --------------------------------------------------
# 4. FastAPI Lifespan
# --------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield


# --------------------------------------------------
# 5. Create FastAPI Application (ONLY ONCE)
# --------------------------------------------------

app = FastAPI(
    title="Twiggy Genie",
    description="AI-powered food ordering platform",
    version="1.0.0",
    lifespan=lifespan,
)


# --------------------------------------------------
# 6. Mount MCP Server
# --------------------------------------------------

app.mount("/mcp", mcp_app)


# --------------------------------------------------
# 7. Frontend and Routers
# --------------------------------------------------

@app.get("/", include_in_schema=False)
async def home():
    return FileResponse("static/index.html")


app.mount(
    "/ui",
    StaticFiles(directory="static", html=True),
    name="ui"
)

app.include_router(chat_router)
app.include_router(restaurant_router)


# --------------------------------------------------
# 8. Cart Helper
# --------------------------------------------------

def get_user_cart(token: str):

    if token not in CARTS:
        CARTS[token] = {
            "restaurant_id": None,
            "items": {}
        }

    return CARTS[token]


# --------------------------------------------------
# 9. Request Models
# --------------------------------------------------

class ProfileRequest(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: List[str] = Field(default_factory=list)
    city: str
    budget: float = Field(default=500, gt=0)
    address: Optional[str] = None
    user_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    user_lng: Optional[float] = Field(default=None, ge=-180, le=180)


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=10)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str


# --------------------------------------------------
# 10. Restaurant Menu
# --------------------------------------------------

@app.get("/api/restaurants/{restaurant_id}/menu")
def get_menu(restaurant_id: str):

    restaurant = next(
        (r for r in RESTAURANTS if r["id"] == restaurant_id),
        None
    )

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    restaurant_dishes = [
        dish for dish in DISHES
        if dish["restaurant_id"] == restaurant_id
    ]

    return {
        "restaurant_id": restaurant_id,
        "restaurant_name": restaurant["name"],
        "is_open": restaurant["is_open"],
        "count": len(restaurant_dishes),
        "dishes": restaurant_dishes
    }


# --------------------------------------------------
# 11. Filter Restaurant Menu
# --------------------------------------------------

@app.get("/api/restaurants/{restaurant_id}/menu/filter")
def filter_menu(
    restaurant_id: str,
    diet: str = "veg",
    allergens: str = ""
):

    restaurant = next(
        (r for r in RESTAURANTS if r["id"] == restaurant_id),
        None
    )

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    blocked_allergens = {
        item.strip().lower()
        for item in allergens.split(",")
        if item.strip()
    }

    filtered_dishes = []

    for dish in DISHES:

        if dish["restaurant_id"] != restaurant_id:
            continue

        if diet == "veg" and dish["veg_type"] != "veg":
            continue

        if diet == "jain" and not dish["jain_friendly"]:
            continue

        if diet == "eggetarian" and dish["veg_type"] == "nonveg":
            continue

        dish_allergens = {
            item.lower() for item in dish["allergens"]
        }

        if blocked_allergens.intersection(dish_allergens):
            continue

        filtered_dishes.append(dish)

    return {
        "restaurant_id": restaurant_id,
        "diet": diet,
        "excluded_allergens": list(blocked_allergens),
        "count": len(filtered_dishes),
        "dishes": filtered_dishes
    }


# --------------------------------------------------
# 12. Add Item to Cart
# --------------------------------------------------

@app.post("/api/cart/items")
def add_to_cart(
    request: AddToCartRequest,
    token: str = Depends(get_current_token)
):

    cart = get_user_cart(token)
    profile = USER_PROFILES[token]

    dish = next(
        (d for d in DISHES if d["id"] == request.dish_id),
        None
    )

    if dish is None:
        raise HTTPException(
            status_code=404,
            detail="Dish not found"
        )

    restaurant = next(
        (r for r in RESTAURANTS if r["id"] == dish["restaurant_id"]),
        None
    )

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    if not restaurant["is_open"]:
        raise HTTPException(
            status_code=400,
            detail="Restaurant is currently closed"
        )

    if restaurant["city"].strip().casefold() != profile["city"].strip().casefold():
        raise HTTPException(
            status_code=400,
            detail=f"This restaurant is not available in your selected city: {profile['city']}"
        )

    diet = profile["diet"]
    veg_type = dish["veg_type"]

    if diet == "veg" and veg_type != "veg":
        raise HTTPException(
            status_code=400,
            detail="This dish is not suitable for a vegetarian profile"
        )

    if diet == "jain" and not dish["jain_friendly"]:
        raise HTTPException(
            status_code=400,
            detail="This dish is not Jain-friendly"
        )

    if diet == "eggetarian" and veg_type == "nonveg":
        raise HTTPException(
            status_code=400,
            detail="Non-vegetarian dishes are not allowed for an eggetarian profile"
        )

    blocked_allergens = {
        allergen.strip().casefold()
        for allergen in profile["allergens"]
    }

    dish_allergens = {
        allergen.strip().casefold()
        for allergen in dish["allergens"]
    }

    conflicting_allergens = blocked_allergens.intersection(dish_allergens)

    if conflicting_allergens:
        raise HTTPException(
            status_code=400,
            detail=f"Dish contains restricted allergens: {', '.join(sorted(conflicting_allergens))}"
        )

    if (
        cart["restaurant_id"] is not None
        and cart["restaurant_id"] != restaurant["id"]
    ):
        raise HTTPException(
            status_code=400,
            detail="Clear your cart before adding from another restaurant"
        )

    current_total = sum(
        item["price"] * item["quantity"]
        for item in cart["items"].values()
    )

    existing_quantity = cart["items"].get(
        dish["id"], {}
    ).get("quantity", 0)

    new_total = current_total + dish["price"] * request.quantity

    if new_total > profile["budget"]:
        raise HTTPException(
            status_code=400,
            detail=f"Adding this dish exceeds your budget of Rs. {profile['budget']}"
        )

    cart["restaurant_id"] = restaurant["id"]

    if dish["id"] in cart["items"]:
        cart["items"][dish["id"]]["quantity"] = (
            existing_quantity + request.quantity
        )
    else:
        cart["items"][dish["id"]] = {
            "dish_id": dish["id"],
            "name": dish["name"],
            "price": dish["price"],
            "quantity": request.quantity
        }

    total = sum(
        item["price"] * item["quantity"]
        for item in cart["items"].values()
    )

    return {
        "message": "Item added to cart successfully",
        "restaurant_id": cart["restaurant_id"],
        "items": list(cart["items"].values()),
        "total": total,
        "budget": profile["budget"],
        "remaining_budget": profile["budget"] - total
    }


# --------------------------------------------------
# 13. View Cart
# --------------------------------------------------

@app.get("/api/cart")
def view_cart(
    token: str = Depends(get_current_token)
):

    cart = get_user_cart(token)

    if not cart["items"]:
        return {
            "restaurant_id": cart["restaurant_id"],
            "items": [],
            "item_count": 0,
            "total": 0
        }

    total = sum(
        item["price"] * item["quantity"]
        for item in cart["items"].values()
    )

    item_count = sum(
        item["quantity"]
        for item in cart["items"].values()
    )

    return {
        "restaurant_id": cart["restaurant_id"],
        "items": list(cart["items"].values()),
        "item_count": item_count,
        "total": total
    }


# --------------------------------------------------
# 14. Preview Order
# --------------------------------------------------

@app.post("/api/orders/preview")
def preview_order(
    token: str = Depends(get_current_token)
):

    cart = get_user_cart(token)
    profile = USER_PROFILES[token]

    if not cart["items"]:
        raise HTTPException(
            status_code=400,
            detail="Your cart is empty"
        )

    restaurant = next(
        (r for r in RESTAURANTS if r["id"] == cart["restaurant_id"]),
        None
    )

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    if not restaurant["is_open"]:
        raise HTTPException(
            status_code=400,
            detail="Restaurant is currently closed"
        )

    if restaurant["city"].strip().casefold() != profile["city"].strip().casefold():
        raise HTTPException(
            status_code=400,
            detail="Restaurant does not match your selected city"
        )

    for item in cart["items"].values():

        dish = next(
            (d for d in DISHES if d["id"] == item["dish_id"]),
            None
        )

        if dish is None:
            raise HTTPException(
                status_code=404,
                detail=f"Dish not found: {item['dish_id']}"
            )

        if profile["diet"] == "veg" and dish["veg_type"] != "veg":
            raise HTTPException(
                status_code=400,
                detail=f"{dish['name']} is not suitable for a vegetarian profile"
            )

        if profile["diet"] == "jain" and not dish["jain_friendly"]:
            raise HTTPException(
                status_code=400,
                detail=f"{dish['name']} is not Jain-friendly"
            )

        if profile["diet"] == "eggetarian" and dish["veg_type"] == "nonveg":
            raise HTTPException(
                status_code=400,
                detail=f"{dish['name']} is not suitable for an eggetarian profile"
            )

        blocked_allergens = {
            a.strip().casefold()
            for a in profile["allergens"]
        }

        dish_allergens = {
            a.strip().casefold()
            for a in dish["allergens"]
        }

        if blocked_allergens.intersection(dish_allergens):
            raise HTTPException(
                status_code=400,
                detail=f"{dish['name']} contains restricted allergens"
            )

    total = sum(
        item["price"] * item["quantity"]
        for item in cart["items"].values()
    )

    if total > profile["budget"]:
        raise HTTPException(
            status_code=400,
            detail=f"Order exceeds your budget of Rs. {profile['budget']}"
        )

    prep_minutes = max(
        next(
            d for d in DISHES
            if d["id"] == item["dish_id"]
        )["prep_minutes"]
        for item in cart["items"].values()
    )

    eta = calculate_eta(
        restaurant_lat=restaurant["lat"],
        restaurant_lng=restaurant["lng"],
        user_lat=profile["user_lat"],
        user_lng=profile["user_lng"],
        prep_minutes=prep_minutes
    )

    confirmation_id = str(uuid4())

    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

    ORDER_PREVIEWS[confirmation_id] = {
        "user_token": token,
        "restaurant_id": restaurant["id"],
        "items": list(cart["items"].values()),
        "total": total,
        "eta": eta,
        "expires_at": expires_at
    }

    return {
        "message": "Please review your order and confirm",
        "confirmation_id": confirmation_id,
        "restaurant_name": restaurant["name"],
        "items": list(cart["items"].values()),
        "total": total,
        "budget": profile["budget"],
        "remaining_budget": profile["budget"] - total,
        "estimated_delivery": eta,
        "expires_at": expires_at.isoformat(),
        "requires_confirmation": True,
        "requires_high_value_confirmation": total > HIGH_VALUE_THRESHOLD
    }


# --------------------------------------------------
# 15. Place Order
# --------------------------------------------------

@app.post("/api/orders/place")
def place_order(
    request: PlaceOrderRequest,
    token: str = Depends(get_current_token)
):

    preview = ORDER_PREVIEWS.get(request.confirmation_id)

    if preview is None:
        raise HTTPException(
            status_code=404,
            detail="Invalid confirmation ID"
        )

    if preview["user_token"] != token:
        raise HTTPException(
            status_code=403,
            detail="You cannot place another user's order"
        )

    if datetime.now(timezone.utc) > preview["expires_at"]:
        del ORDER_PREVIEWS[request.confirmation_id]

        raise HTTPException(
            status_code=400,
            detail="Order preview has expired. Please preview again."
        )

    profile = USER_PROFILES[token]

    restaurant = next(
        (r for r in RESTAURANTS if r["id"] == preview["restaurant_id"]),
        None
    )

    if restaurant is None or not restaurant["is_open"]:
        raise HTTPException(
            status_code=400,
            detail="Restaurant is currently unavailable"
        )

    if restaurant["city"].strip().casefold() != profile["city"].strip().casefold():
        raise HTTPException(
            status_code=400,
            detail="Restaurant does not match your selected city"
        )

    for item in preview["items"]:

        dish = next(
            (d for d in DISHES if d["id"] == item["dish_id"]),
            None
        )

        if dish is None:
            raise HTTPException(
                status_code=404,
                detail=f"Dish not found: {item['dish_id']}"
            )

        if dish["restaurant_id"] != restaurant["id"]:
            raise HTTPException(
                status_code=400,
                detail="Dish does not belong to the selected restaurant"
            )

        if profile["diet"] == "veg" and dish["veg_type"] != "veg":
            raise HTTPException(
                status_code=400,
                detail=f"{dish['name']} is not suitable for a vegetarian profile"
            )

        if profile["diet"] == "jain" and not dish["jain_friendly"]:
            raise HTTPException(
                status_code=400,
                detail=f"{dish['name']} is not Jain-friendly"
            )

        if profile["diet"] == "eggetarian" and dish["veg_type"] == "nonveg":
            raise HTTPException(
                status_code=400,
                detail=f"{dish['name']} is not suitable for an eggetarian profile"
            )

        blocked_allergens = {
            a.strip().casefold()
            for a in profile["allergens"]
        }

        dish_allergens = {
            a.strip().casefold()
            for a in dish["allergens"]
        }

        if blocked_allergens.intersection(dish_allergens):
            raise HTTPException(
                status_code=400,
                detail=f"{dish['name']} contains restricted allergens"
            )

        if item["price"] != dish["price"]:
            raise HTTPException(
                status_code=400,
                detail="Dish price has changed. Please preview again."
            )

    total = sum(
        next(d for d in DISHES if d["id"] == item["dish_id"])["price"]
        * item["quantity"]
        for item in preview["items"]
    )

    if total != preview["total"]:
        raise HTTPException(
            status_code=400,
            detail="Order total has changed. Please preview again."
        )

    if total > profile["budget"]:
        raise HTTPException(
            status_code=400,
            detail=f"Order exceeds your budget of Rs. {profile['budget']}"
        )

    # High-value orders require a second explicit confirmation.
    if total > HIGH_VALUE_THRESHOLD and not preview.get("high_value_acknowledged"):
        preview["high_value_acknowledged"] = True

        raise HTTPException(
            status_code=409,
            detail={
                "code": "HIGH_VALUE_CONFIRMATION_REQUIRED",
                "message": (
                    f"This order totals Rs. {total}, above Rs. {HIGH_VALUE_THRESHOLD}. "
                    "Please confirm again to place it."
                ),
                "total": total
            }
        )

    order_id = str(uuid4())

    order = {
        "order_id": order_id,
        "user_token": token,
        "restaurant_id": preview["restaurant_id"],
        "restaurant_name": restaurant["name"],
        "items": preview["items"],
        "total": total,
        "status": "PLACED",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "eta": preview["eta"]
    }

    ORDERS[order_id] = order

    del ORDER_PREVIEWS[request.confirmation_id]

    cart = get_user_cart(token)
    cart["items"].clear()
    cart["restaurant_id"] = None

    return {
        "message": "Order placed successfully",
        "order_id": order_id,
        "restaurant_id": order["restaurant_id"],
        "restaurant_name": order["restaurant_name"],
        "items": order["items"],
        "total": order["total"],
        "status": order["status"],
        "created_at": order["created_at"]
    }


# --------------------------------------------------
# 16. Track Order
# --------------------------------------------------

@app.get("/api/orders/{order_id}")
def track_order(
    order_id: str,
    token: str = Depends(get_current_token)
):

    order = ORDERS.get(order_id)

    if order is None:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if order["user_token"] != token:
        raise HTTPException(
            status_code=403,
            detail="You cannot access another user's order"
        )

    if order["status"] != "CANCELLED":

        created_at = datetime.fromisoformat(order["created_at"])

        elapsed_seconds = (
            datetime.now(timezone.utc) - created_at
        ).total_seconds()

        current_status = "PLACED"

        for seconds, status in ORDER_TIME_THRESHOLDS:
            if elapsed_seconds >= seconds:
                current_status = status

        order["status"] = current_status

    return {
        "order_id": order["order_id"],
        "restaurant_name": order["restaurant_name"],
        "items": order["items"],
        "total": order["total"],
        "status": order["status"],
        "created_at": order["created_at"],
        "elapsed_seconds": round(
            (
                datetime.now(timezone.utc)
                - datetime.fromisoformat(order["created_at"])
            ).total_seconds(),
            2
        ),
        "estimated_delivery": order["eta"]
    }


# --------------------------------------------------
# 17. Cancel Order
# --------------------------------------------------

@app.post("/api/orders/{order_id}/cancel")
def cancel_order(
    order_id: str,
    token: str = Depends(get_current_token)
):

    order = ORDERS.get(order_id)

    if order is None:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if order["user_token"] != token:
        raise HTTPException(
            status_code=403,
            detail="You cannot cancel another user's order"
        )

    if order["status"] not in ["PLACED", "ACCEPTED"]:
        raise HTTPException(
            status_code=400,
            detail=f"Order cannot be cancelled because its status is {order['status']}"
        )

    order["status"] = "CANCELLED"

    return {
        "message": "Order cancelled successfully",
        "order_id": order_id,
        "status": order["status"]
    }


# --------------------------------------------------
# 18. Calculate City Centre
# --------------------------------------------------

def city_centre(city: str):
    """Average restaurant location in a city."""

    key = city.strip().casefold()

    points = [
        (r["lat"], r["lng"])
        for r in RESTAURANTS
        if r["city"].strip().casefold() == key
    ]

    if not points:
        points = [
            (r["lat"], r["lng"])
            for r in RESTAURANTS
        ]

    if not points:
        raise HTTPException(
            status_code=400,
            detail="No restaurant location data is available"
        )

    return (
        sum(p[0] for p in points) / len(points),
        sum(p[1] for p in points) / len(points)
    )


# --------------------------------------------------
# 19. Create Evaluation Token
# --------------------------------------------------

@app.post("/api/eval/token")
def create_eval_token(profile: ProfileRequest):

    token = secrets.token_urlsafe(32)

    lat = profile.user_lat
    lng = profile.user_lng

    if lat is None or lng is None:
        lat, lng = city_centre(profile.city)

    USER_PROFILES[token] = {
        "diet": profile.diet,
        "allergens": profile.allergens,
        "city": profile.city,
        "budget": profile.budget,
        "user_lat": lat,
        "user_lng": lng
    }

    return {"token": token}
