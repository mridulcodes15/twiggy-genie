import json

import pytest

from app.eta import CITY_CENTRES, distance_km, find_city, travel_minutes
from app.models import Restaurant
from app.seed import DATA_DIR

RESTAURANTS = {r["id"]: r for r in json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8")) if r["is_open"]}
DISHES = [d for d in json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8")) if d["restaurant_id"] in RESTAURANTS]


def test_distance_of_one_degree_of_latitude():
    assert distance_km(12, 77, 13, 77) == pytest.approx(111.2, abs=0.1)


def test_travel_time():
    lat, lng = CITY_CENTRES["Pune"]
    assert travel_minutes(Restaurant(city="Pune", lat=lat, lng=lng), "Pune") == 0
    # 0.05 degrees north = 5.56 km; x 1.3 = 7.23 km; at 25 km/h = 17.3 minutes, rounded up
    assert travel_minutes(Restaurant(city="Pune", lat=lat + 0.05, lng=lng), "pune ") == 18


def test_no_travel_time_to_another_city():
    assert travel_minutes(Restaurant(city="Pune", lat=18.5, lng=73.8), "Mumbai") is None


def test_city_spellings():
    assert find_city("Bangalore") == "Bengaluru"
    assert find_city(" new delhi ") == "Delhi"
    assert find_city("Atlantis") is None


def eta(dish):
    """Measured from the city centre, as for everybody who shares no location."""
    place = RESTAURANTS[dish["restaurant_id"]]
    return dish["prep_minutes"] + travel_minutes(Restaurant(city=place["city"], lat=place["lat"], lng=place["lng"]), place["city"])


def test_times_in_the_real_data_are_realistic():
    times = sorted(eta(dish) for dish in DISHES)
    usual = [minutes for minutes in times if 25 <= minutes <= 60]
    assert len(usual) / len(times) > 0.85
    assert 35 <= times[len(times) // 2] <= 45  # the middle one
    assert times[-1] <= 70


@pytest.mark.parametrize("city", CITY_CENTRES)
def test_thirty_minutes_is_possible_in_every_city(city):
    quick = [d for d in DISHES if RESTAURANTS[d["restaurant_id"]]["city"] == city and eta(d) <= 30]
    assert any(d["jain_friendly"] for d in quick)  # the strictest diet
    # intents.json: "something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"
    assert any(d["veg_type"] == "veg" and d["spice_level"] >= 4 and d["price"] < 300 and "peanut" not in d["allergens"] for d in quick)
