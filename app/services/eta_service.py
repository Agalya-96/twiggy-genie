from app.services.location_service import calculate_distance


def calculate_eta(
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float,
    user_lng: float,
    prep_minutes: int
) -> dict:

    distance_km = calculate_distance(
        restaurant_lat,
        restaurant_lng,
        user_lat,
        user_lng
    )

    average_speed_kmph = 20

    travel_minutes = (distance_km / average_speed_kmph) * 60

    total_eta = prep_minutes + travel_minutes

    return {
        "distance_km": round(distance_km, 2),
        "prep_minutes": prep_minutes,
        "travel_minutes": round(travel_minutes),
        "total_eta_minutes": round(total_eta)
    }