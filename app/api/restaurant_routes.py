from fastapi import APIRouter, Query, Depends, HTTPException

from app.data_loader import load_restaurants, load_dishes
from app.auth import get_current_token
from app.profile_store import USER_PROFILES
from app.services.eta_service import calculate_eta

router = APIRouter()

RESTAURANTS = load_restaurants()
DISHES = load_dishes()


@router.get("/api/restaurants")
def search_restaurants(
    city: str = Query(..., min_length=2),
    token: str = Depends(get_current_token)
):
    profile = USER_PROFILES[token]

    search_city = city.strip().casefold()

    if search_city != profile["city"].strip().casefold():
        raise HTTPException(
        status_code=403,
        detail="You can only search restaurants in your registered city"
        )

    matching_restaurants = [
        restaurant
        for restaurant in RESTAURANTS
        if restaurant["city"].strip().casefold() == search_city
    ]

    results = []

    for restaurant in matching_restaurants:

        restaurant_dishes = [
            dish for dish in DISHES
            if dish["restaurant_id"] == restaurant["id"]
        ]

        # Use the shortest preparation time as a basic
        # restaurant-level estimate for now.
        prep_minutes = min(
            dish["prep_minutes"] for dish in restaurant_dishes
        )

        eta = calculate_eta(
            restaurant["lat"],
            restaurant["lng"],
            profile["user_lat"],
            profile["user_lng"],
            prep_minutes
        )

        results.append({
            "id": restaurant["id"],
            "name": restaurant["name"],
            "city": restaurant["city"],
            "cuisine": restaurant["cuisine"],
            "rating": restaurant["rating"],
            "is_open": restaurant["is_open"],
            "price_band": restaurant["price_band"],
            "distance_km": eta["distance_km"],
            "estimated_delivery_minutes": eta["total_eta_minutes"]
        })
    results.sort(key=lambda restaurant: restaurant["distance_km"])
    return {
        "city": city,
        "count": len(results),
        "restaurants": results
    }