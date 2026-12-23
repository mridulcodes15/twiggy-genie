"""Delivery time = prep time + travel time.

Travel is measured from the user's location if they shared one, and from the city centre if not.
The numbers here are our own estimates; the dataset does not define them. DECISIONS.md 116 shows how they were chosen.
"""
import math

from .models import Restaurant

ROAD_FACTOR = 1.3  # roads are longer than a straight line
SPEED_KMPH = 25  # a scooter in city traffic, signals included
EARTH_RADIUS_KM = 6371

CITY_CENTRES = {  # (lat, lng)
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Pune": (18.5204, 73.8567),
    "Chennai": (13.0827, 80.2707),
}

MAX_CITY_DISTANCE_KM = 20  # further from the centre than this, almost nothing could arrive within the hour

CITY_ALIASES = {"bangalore": "Bengaluru", "bombay": "Mumbai", "new delhi": "Delhi", "madras": "Chennai",
                "poona": "Pune"}


def find_city(text: str) -> str | None:
    """'bangalore' -> 'Bengaluru'. None if we do not deliver there."""
    word = text.strip().lower()
    names = {name.lower(): name for name in CITY_CENTRES}
    return names.get(word) or CITY_ALIASES.get(word)


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Straight-line distance over the Earth's surface (the haversine formula)."""
    lat1, lng1, lat2, lng2 = map(math.radians, (lat1, lng1, lat2, lng2))
    a = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def nearest_city(lat: float, lng: float) -> str | None:
    """The closest city we deliver in, or None if even that one is too far away."""
    def distance_to(city: str) -> float:
        return distance_km(lat, lng, *CITY_CENTRES[city])

    closest = min(CITY_CENTRES, key=distance_to)
    return closest if distance_to(closest) <= MAX_CITY_DISTANCE_KM else None


def travel_minutes(restaurant: Restaurant, user_city: str, location: tuple[float, float] | None = None) -> int | None:
    """None if the restaurant is not in the user's city, because it cannot deliver to them."""
    if find_city(user_city) != restaurant.city:
        return None
    start = location or CITY_CENTRES[restaurant.city]
    km = distance_km(restaurant.lat, restaurant.lng, *start) * ROAD_FACTOR
    return math.ceil(km / SPEED_KMPH * 60)
