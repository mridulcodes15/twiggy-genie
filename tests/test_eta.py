import pytest

from app.eta import CITY_CENTRES, distance_km, find_city, travel_minutes
from app.models import Restaurant


def test_distance_of_one_degree_of_latitude():
    assert distance_km(12, 77, 13, 77) == pytest.approx(111.2, abs=0.1)


def test_travel_time():
    lat, lng = CITY_CENTRES["Pune"]
    assert travel_minutes(Restaurant(city="Pune", lat=lat, lng=lng), "Pune") == 0
    # 0.05 degrees north = 5.56 km; x 1.3 = 7.23 km; at 20 km/h = 21.7 minutes, rounded up
    assert travel_minutes(Restaurant(city="Pune", lat=lat + 0.05, lng=lng), "pune ") == 22


def test_no_travel_time_to_another_city():
    assert travel_minutes(Restaurant(city="Pune", lat=18.5, lng=73.8), "Mumbai") is None


def test_city_spellings():
    assert find_city("Bangalore") == "Bengaluru"
    assert find_city(" new delhi ") == "Delhi"
    assert find_city("Atlantis") is None
