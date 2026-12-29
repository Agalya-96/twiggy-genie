from mcp.server.fastmcp import FastMCP, Context
from mcp.server.transport_security import TransportSecuritySettings
from app.data_loader import load_restaurants, load_dishes
import httpx
import os
# --------------------------------------------------
# 1. MCP Server Configuration
# --------------------------------------------------

mcp = FastMCP(
    "Twiggy Genie",
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "twiggy-genie-a493.onrender.com",
            "twiggy-genie-a493.onrender.com:*",
        ],
        allowed_origins=[
            "https://twiggy-genie-a493.onrender.com",
        ],
    ),
)

PORT = os.getenv("PORT", "8000")

BACKEND_URL = os.getenv(
    "BACKEND_URL",
    f"http://127.0.0.1:{PORT}"
)

print(f"MCP Backend URL: {BACKEND_URL}")


# --------------------------------------------------
# 2. Authentication and Backend Communication
# --------------------------------------------------


def resolve_token(ctx: Context | None, user_token: str = "") -> str:
    """Prefer Authorization: Bearer header; fall back to argument."""
    try:
        if ctx is not None:
            auth = ctx.request_context.request.headers.get("authorization", "")
            if auth.lower().startswith("bearer "):
                return auth[7:].strip()
    except Exception:
        pass

    return user_token


async def call_backend(
    method: str,
    path: str,
    token: str,
    payload: dict | None = None
) -> dict:

    if not token:
        return {
            "status_code": 401,
            "result": {"detail": "Missing bearer token"}
        }

    url = f"{BACKEND_URL}{path}"

    print("\n========== BACKEND REQUEST ==========")
    print(f"Method: {method}")
    print(f"URL: {url}")

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.request(
                method,
                url,
                headers={"Authorization": f"Bearer {token}"},
                json=payload
            )

        print(f"Status: {response.status_code}")
        print(f"Response: {response.text}")
        print("========== END BACKEND REQUEST ==========\n")

    except httpx.RequestError as exc:
        print(f"BACKEND CONNECTION ERROR: {repr(exc)}")

        return {
            "status_code": 503,
            "result": {
                "detail": f"Backend connection failed: {str(exc)}"
            }
        }

    try:
        body = response.json()
    except ValueError:
        body = {"detail": response.text}

    return {
        "status_code": response.status_code,
        "result": body
    }

# --------------------------------------------------
# 3. Load Dataset
# --------------------------------------------------

RESTAURANTS = load_restaurants()
DISHES = load_dishes()

# Restaurant IDs that offer at least one vegetarian dish
VEG_RESTAURANT_IDS = {
    dish["restaurant_id"]
    for dish in DISHES
    if str(dish.get("veg_type", "")).lower() == "veg"
}


# --------------------------------------------------
# 4. Shared Restaurant Menu Lookup
# --------------------------------------------------

def _find_menu(
    restaurant_id: str = "",
    restaurant_name: str = ""
) -> dict:
    """
    Find a restaurant using its ID or name
    and return its complete menu.
    """

    if not restaurant_id and not restaurant_name:
        return {
            "error": "Please provide restaurant_id or restaurant_name."
        }

    restaurant = None

    # Search using restaurant ID
    if restaurant_id:
        restaurant = next(
            (
                item for item in RESTAURANTS
                if str(item.get("id", "")).strip().casefold()
                == restaurant_id.strip().casefold()
            ),
            None
        )

    # Search using restaurant name
    elif restaurant_name:
        search_name = restaurant_name.strip().casefold()

        # First try exact match
        matches = [
            item for item in RESTAURANTS
            if str(item.get("name", "")).strip().casefold()
            == search_name
        ]

        # If no exact match, try partial matching
        if not matches:
            matches = [
                item for item in RESTAURANTS
                if search_name in str(item.get("name", "")).casefold()
            ]

        if len(matches) > 1:
            return {
                "error": "Multiple restaurants found. Please provide the restaurant_id.",
                "matches": [
                    {
                        "id": item.get("id"),
                        "name": item.get("name")
                    }
                    for item in matches
                ]
            }

        if matches:
            restaurant = matches[0]

    if not restaurant:
        return {
            "error": "Restaurant not found.",
            "restaurant_id": restaurant_id,
            "restaurant_name": restaurant_name
        }

    # Retrieve all dishes belonging to this restaurant
    menu = [
        dish for dish in DISHES
        if str(dish.get("restaurant_id", "")).strip()
        == str(restaurant.get("id", "")).strip()
    ]

    return {
        "restaurant": restaurant,
        "restaurant_id": restaurant.get("id"),
        "restaurant_name": restaurant.get("name"),
        "count": len(menu),
        "dishes": menu
    }


# --------------------------------------------------
# 5. Restaurant Search
# --------------------------------------------------

@mcp.tool()
def search_restaurants(
    city: str,
    cuisine: str = "",
    max_price_band: int = 4,
    min_rating: float = 0.0
) -> dict:
    """
    Search restaurants by city, cuisine, price band and rating.
    """

    results = []

    for restaurant in RESTAURANTS:

        if restaurant["city"].strip().casefold() != city.strip().casefold():
            continue

        if not restaurant["is_open"]:
            continue

        if cuisine:
            cuisine_filter = cuisine.strip().casefold()

            if cuisine_filter in ["vegetarian", "veg"]:
                if restaurant["id"] not in VEG_RESTAURANT_IDS:
                    continue
            else:
                if cuisine_filter not in restaurant["cuisine"].casefold():
                    continue

        if restaurant["price_band"] > max_price_band:
            continue

        if restaurant["rating"] < min_rating:
            continue

        results.append(restaurant)

    return {
        "city": city,
        "count": len(results),
        "restaurants": results
    }


# --------------------------------------------------
# 6. Dish Search
# --------------------------------------------------

@mcp.tool()
def search_dishes(
    restaurant_id: str = "",
    keyword: str = "",
    veg_type: str = "",
    max_price: float = 10000,
    jain_friendly: bool | None = None,
    excluded_allergens: list[str] | None = None,
    limit: int = 20
) -> dict:
    """
    Search dishes by restaurant, name, dietary preference,
    price, Jain preference and excluded allergens.
    """

    results = []

    for dish in DISHES:

        if restaurant_id and dish["restaurant_id"] != restaurant_id:
            continue

        if keyword and keyword.casefold() not in dish["name"].casefold():
            continue

        if veg_type and dish["veg_type"].casefold() != veg_type.casefold():
            continue

        if dish["price"] > max_price:
            continue

        if jain_friendly is not None:
            if dish["jain_friendly"] != jain_friendly:
                continue

        if excluded_allergens:
            dish_allergens = {
                allergen.casefold()
                for allergen in dish["allergens"]
            }

            blocked_allergens = {
                allergen.casefold()
                for allergen in excluded_allergens
            }

            if dish_allergens.intersection(blocked_allergens):
                continue

        results.append(dish)

    return {
        "count": len(results),
        "returned": min(len(results), limit),
        "dishes": results[:limit]
    }


# --------------------------------------------------
# 7. Get Restaurant Menu
# --------------------------------------------------

@mcp.tool()
def get_menu(
    restaurant_id: str = "",
    restaurant_name: str = ""
) -> dict:
    """
    Get a restaurant's complete menu by ID or name.
    """
    return _find_menu(restaurant_id, restaurant_name)


# Backward compatibility with existing Gemini agent
@mcp.tool()
def get_restaurant_menu(
    restaurant_id: str = "",
    restaurant_name: str = ""
) -> dict:
    """
    Backward-compatible alias of get_menu.
    """
    return _find_menu(restaurant_id, restaurant_name)


# --------------------------------------------------
# 8. Cart Management
# --------------------------------------------------

@mcp.tool()
async def add_to_cart(
    dish_id: str,
    quantity: int = 1,
    ctx: Context = None,
    user_token: str = ""
) -> dict:
    """
    Add a dish to the authenticated user's cart.
    """

    token = resolve_token(ctx, user_token)

    return await call_backend(
        "POST",
        "/api/cart/items",
        token,
        {"dish_id": dish_id, "quantity": quantity}
    )


@mcp.tool()
async def view_cart(
    ctx: Context = None,
    user_token: str = ""
) -> dict:
    """
    Retrieve the authenticated user's current cart.
    """

    return await call_backend(
        "GET",
        "/api/cart",
        resolve_token(ctx, user_token)
    )


# --------------------------------------------------
# 9. Order Preview and Placement
# --------------------------------------------------

@mcp.tool()
async def preview_order(
    ctx: Context = None,
    user_token: str = ""
) -> dict:
    """
    Generate an order preview and confirmation ID.
    Does not place the order.
    """

    return await call_backend(
        "POST",
        "/api/orders/preview",
        resolve_token(ctx, user_token)
    )


@mcp.tool()
async def place_order(
    confirmation_id: str,
    user_confirmed: bool = True,
    ctx: Context = None,
    user_token: str = ""
) -> dict:
    """
    Place an order using a valid confirmation ID.
    """

    if not user_confirmed:
        return {
            "status": "blocked",
            "message": "Order not placed. Explicit user confirmation is required."
        }

    return await call_backend(
        "POST",
        "/api/orders/place",
        resolve_token(ctx, user_token),
        {"confirmation_id": confirmation_id}
    )


# --------------------------------------------------
# 10. Order Tracking
# --------------------------------------------------

@mcp.tool()
async def track_order(
    order_id: str,
    ctx: Context = None,
    user_token: str = ""
) -> dict:
    """
    Track an order using its order ID.
    """

    return await call_backend(
        "GET",
        f"/api/orders/{order_id}",
        resolve_token(ctx, user_token)
    )


# --------------------------------------------------
# 11. Order Cancellation
# --------------------------------------------------

@mcp.tool()
async def cancel_order(
    order_id: str,
    ctx: Context = None,
    user_token: str = ""
) -> dict:
    """
    Cancel an eligible order using its order ID.
    """

    return await call_backend(
        "POST",
        f"/api/orders/{order_id}/cancel",
        resolve_token(ctx, user_token)
    )



