"""Sharing a location is optional. It changes the delivery time and nothing else."""
import pytest

from app.eta import CITY_CENTRES, MAX_CITY_DISTANCE_KM, distance_km, nearest_city, travel_minutes
from app.models import Restaurant

R001 = (13.04221, 77.61355)  # the restaurant of dish D0001, in the north of Bengaluru
SOUTH = (12.85, 77.6)  # also Bengaluru, about 21 km away from it


def share(client, headers, place):
    return client.put("/api/me/location", headers=headers, json={"latitude": place[0], "longitude": place[1]})


@pytest.mark.parametrize("city", CITY_CENTRES)
def test_nearest_city_at_each_centre(city):
    assert nearest_city(*CITY_CENTRES[city]) == city


def test_nearest_city_between_and_far_away():
    assert nearest_city(18.59, 73.74) == "Pune"  # Hinjawadi
    assert nearest_city(19.03, 73.03) == "Mumbai"  # Navi Mumbai
    assert nearest_city(18.75, 73.41) is None  # Lonavala, between the two
    assert nearest_city(26.91, 75.79) is None  # Jaipur
    assert nearest_city(0, 0) is None


def test_the_edge_of_a_city():
    lat, lng = CITY_CENTRES["Delhi"]
    degrees = MAX_CITY_DISTANCE_KM / distance_km(0, 0, 1, 0)  # km -> degrees north
    assert nearest_city(lat + degrees * 0.999, lng) == "Delhi"
    assert nearest_city(lat + degrees * 1.001, lng) is None


def test_travel_time_with_and_without_location():
    restaurant = Restaurant(city="Pune", lat=18.5204, lng=73.8567)  # in the very centre
    assert travel_minutes(restaurant, "Pune") == 0
    assert travel_minutes(restaurant, "Pune", None) == 0
    assert travel_minutes(restaurant, "Pune", (18.5704, 73.8567)) == 22  # same sum as in test_eta.py
    assert travel_minutes(restaurant, "Mumbai", (18.5704, 73.8567)) is None  # still only the same city


def test_the_same_new_time_in_search_menu_and_cart(client, login, shop):
    me = login()
    shop.add(me)

    def times():
        search = client.get("/api/restaurants", headers=me, params={"dish": "Dosa"}).json()["restaurants"]
        menu = client.get("/api/restaurants/R001/menu", headers=me).json()["dishes"]
        return (next(r["eta_minutes"] for r in search if r["id"] == "R001") if any(r["id"] == "R001" for r in search)
                else None, menu[0]["eta_minutes"], shop.cart(me)["eta_minutes"])

    centre = times()
    assert share(client, me, R001).status_code == 200
    near = times()
    share(client, me, SOUTH)
    far = times()
    assert near[1] < centre[1] < far[1]
    assert near[2] < centre[2] < far[2]
    assert near[1] == near[2] and far[1] == far[2]  # D0001 is the only dish in the cart
    assert client.delete("/api/me/location", headers=me).status_code == 200
    assert times() == centre


def test_a_user_without_location_is_unchanged(client, login, shop):
    """/api/eval/token users: no location, and sending one there has no effect."""
    me = login()
    profile = client.get("/api/me", headers=me).json()
    assert profile["latitude"] is None and profile["longitude"] is None
    order = shop.order(me)
    centre = travel_minutes(Restaurant(city="Bengaluru", lat=R001[0], lng=R001[1]), "Bengaluru")
    menu = client.get("/api/restaurants/R001/menu", headers=me).json()["dishes"]
    assert order["eta_minutes"] == menu[0]["prep_minutes"] + centre

    token = client.post("/api/eval/token", json={"diet": "veg", "city": "Pune", "latitude": 18.5, "longitude": 73.8})
    profile = client.get("/api/me", headers={"Authorization": f"Bearer {token.json()['token']}"}).json()
    assert profile["latitude"] is None


def test_it_is_rounded_and_picks_the_city(client, login):
    me = login(city="Mumbai")
    client.put("/api/me", headers=me, json={"diet": "veg", "city": "Mumbai", "address": "1 Hill Road"})
    same_city = share(client, me, (19.0760123, 72.8777456)).json()
    assert (same_city["latitude"], same_city["longitude"]) == (19.076, 72.878)
    assert same_city["address"] == "1 Hill Road"

    moved = share(client, me, CITY_CENTRES["Pune"]).json()
    assert moved["city"] == "Pune"
    assert moved["address"] == ""  # Hill Road is in Mumbai


def test_too_far_away_saves_nothing(client, login):
    me = login()
    before = client.get("/api/me", headers=me).json()
    refused = share(client, me, (26.91, 75.79))
    assert refused.status_code == 409 and "deliver there yet" in refused.json()["detail"]
    assert client.get("/api/me", headers=me).json() == before


@pytest.mark.parametrize("body", [
    '{"latitude": 91, "longitude": 77}', '{"latitude": -91, "longitude": 77}', '{"latitude": 12, "longitude": 181}',
    '{"latitude": 12}', '{"latitude": NaN, "longitude": 77}', '{"latitude": "north", "longitude": 77}', '{}'])
def test_bad_values(client, login, body):
    headers = {**login(), "Content-Type": "application/json"}
    assert client.put("/api/me/location", headers=headers, content=body).status_code == 422


def test_needs_a_login(client):
    assert share(client, {}, R001).status_code == 401
    assert client.delete("/api/me/location").status_code == 401


def test_another_city_by_hand_removes_the_location(client, login):
    me = login()
    share(client, me, R001)
    kept = client.put("/api/me", headers=me, json={"diet": "veg", "city": "bangalore"}).json()
    assert kept["latitude"] == 13.042  # the same city, spelled differently
    gone = client.put("/api/me", headers=me, json={"diet": "veg", "city": "Pune"}).json()
    assert gone["latitude"] is None and gone["longitude"] is None


@pytest.mark.parametrize("change", ["share", "move", "remove"])
def test_a_changed_location_cancels_the_confirmation(client, login, shop, change):
    me = login()
    shop.add(me)
    if change != "share":
        share(client, me, SOUTH)
    confirmation_id = shop.preview_id(me)
    if change == "remove":
        client.delete("/api/me/location", headers=me)
    else:
        share(client, me, R001)
    refused = shop.place(me, confirmation_id)
    assert refused.status_code == 409 and "location changed" in refused.json()["detail"]
    assert shop.cart(me)["items"]  # nothing was ordered
    assert shop.place(me, shop.preview_id(me)).json()["placed"] is True  # a new preview works


def test_the_same_location_again_changes_nothing(client, login, shop):
    me = login()
    share(client, me, SOUTH)
    shop.add(me)
    confirmation_id = shop.preview_id(me)
    share(client, me, SOUTH)
    assert shop.place(me, confirmation_id).json()["placed"] is True


def test_the_second_confirmation_is_cancelled_too(client, login, shop):
    me = login()
    shop.add(me, quantity=6)  # Rs 2,058
    second = shop.place(me, shop.preview_id(me)).json()["confirmation_id"]
    share(client, me, SOUTH)
    assert shop.place(me, second).status_code == 409


def test_the_delivery_address_never_comes_from_the_location(client, login, shop):
    me = login()
    client.put("/api/me", headers=me, json={"diet": "nonveg", "city": "Bengaluru", "address": "5 MG Road"})
    share(client, me, SOUTH)
    shop.add(me)
    confirmation_id = shop.preview_id(me)
    assert shop.place(me, confirmation_id, latitude=1.0, longitude=1.0).status_code == 422
    order = shop.place(me, confirmation_id).json()["order"]
    assert (order["delivery_city"], order["delivery_address"]) == ("Bengaluru", "5 MG Road")
