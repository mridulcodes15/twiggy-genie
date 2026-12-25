"""What somebody eats and where they are: two separate things, at the start and later."""
import pytest

from app.demo import sessions_per_ip
from app.eta import CITY_CENTRES
from app.food_choice import loosens_allergy, outside_choice

DIETS = ("nonveg", "veg", "jain", "eggetarian")


@pytest.fixture(autouse=True)
def fresh_limit():
    sessions_per_ip.reset()


@pytest.fixture
def change(client):
    """change(headers, diet="veg") sends only what is named."""
    return lambda headers, **fields: client.patch("/api/me", headers=headers, json=fields)


def me(client, headers):
    return client.get("/api/me", headers=headers).json()


# ---------- Every city with every food choice ----------

@pytest.mark.parametrize("diet", DIETS)
@pytest.mark.parametrize("city", CITY_CENTRES)
def test_every_city_has_food_for_every_choice(client, shop, city, diet):
    token = client.post("/api/demo/session", json={"diet": diet, "city": city}).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    places = client.get("/api/restaurants", headers=headers).json()["restaurants"]
    assert len(places) >= 5 and all(place["city"] == city and place["is_open"] for place in places)
    for dish in (dish for place in places for dish in place["dishes"]):
        assert dish["allowed"]
        assert diet == "nonveg" or dish["veg_type"] == "veg" or (diet, dish["veg_type"]) == ("eggetarian", "egg")
        assert diet != "jain" or dish["jain_friendly"]
    assert len(client.get("/api/suggestions", headers=headers).json()) >= 3
    assert shop.order(headers, places[0]["dishes"][0]["id"])["delivery_city"] == city


# ---------- Signing up ----------

def sign_up(client, email, **answers):
    return client.post("/api/signup", json={"email": email, "password": "test-password-1", **answers})


def test_signing_up_asks_the_same_two_things(client):
    token = sign_up(client, "two-questions@example.com", diet="eggetarian", allergens=["milk"],
                    location={"latitude": 13.08, "longitude": 80.27}).json()["token"]
    profile = me(client, {"Authorization": f"Bearer {token}"})
    assert (profile["diet"], profile["allergens"], profile["city"], profile["latitude"]) == ("eggetarian", ["dairy"], "Chennai", 13.08)


@pytest.mark.parametrize("answers", [{"diet": "veg"}, {"city": "Pune"}, {"diet": "veg", "city": "Jaipur"}])
def test_signing_up_guesses_nothing(client, answers):
    assert sign_up(client, "guess@example.com", **answers).status_code == 422


# ---------- Later changes ----------

def test_food_and_place_change_apart(client, login, change):
    user = login("nonveg", ["peanut"], "Mumbai", 700)
    change(user, address="1 Hill Road")
    assert change(user, diet="veg").json()["city"] == "Mumbai"
    moved = change(user, city="Pune").json()
    assert (moved["diet"], moved["allergens"], moved["budget"], moved["city"]) == ("veg", ["peanut"], 700, "Pune")
    assert moved["address"] == ""  # Hill Road is in Mumbai
    located = client.put("/api/me/location", headers=user, json={"latitude": 28.61, "longitude": 77.21}).json()
    assert (located["city"], located["diet"], located["allergens"]) == ("Delhi", "veg", ["peanut"])
    assert change(user, diet="nonveg").json()["latitude"] == 28.61
    assert change(user, city="Chennai").json()["latitude"] is None


def test_the_users_tap_may_loosen_the_rules(login, change):
    user = login("jain", ["peanut", "soy"])
    loose = change(user, diet="nonveg", remove_allergens=["peanut"]).json()
    assert (loose["diet"], loose["allergens"]) == ("nonveg", ["soy"])


def test_a_page_that_is_behind_cannot_lose_an_allergy(client, login, change):
    """Genie saves an allergy while the page still shows the old list."""
    user = login()
    client.post("/api/me/restrictions", headers=user, json={"allergens": ["peanut"]})
    assert change(user, add_allergens=["eggs"]).json()["allergens"] == ["egg", "peanut"]


@pytest.mark.parametrize("fields", [{"diet": "vegan"}, {"city": "Jaipur"}, {"allergens": []}, {"budget": 0}, {"is_demo": False}])
def test_wrong_changes_are_refused(login, change, fields):
    assert change(login(), **fields).status_code == 422


def test_needs_a_login(change):
    assert change({}, diet="veg").status_code == 401


@pytest.mark.parametrize("fields, reason", [({"diet": "veg"}, "your diet is veg"), ({"city": "Pune"}, "cannot deliver to Pune"),
                                            ({"add_allergens": ["dairy"]}, "allergic to dairy")])
def test_a_cart_that_no_longer_fits_stays_but_cannot_be_ordered(client, login, shop, change, fields, reason):
    user = login()
    places = client.get("/api/restaurants", headers=user).json()["restaurants"]
    shop.add(user, next(dish["id"] for place in places for dish in place["dishes"]
                        if dish["veg_type"] == "nonveg" and "dairy" in dish["allergens"]))
    before, old_preview = shop.cart(user), shop.preview_id(user)
    change(user, **fields)
    cart = shop.cart(user)
    assert [line["dish_id"] for line in cart["items"]] == [line["dish_id"] for line in before["items"]]  # nothing is gone
    assert reason in " ".join(cart["problems"])
    assert shop.preview_id(user) is None
    assert shop.place(user, old_preview).status_code == 409


def test_a_new_allergy_warns_about_an_order_on_its_way(login, shop, change):
    user = login()
    order = shop.order(user, "D0010")["id"]  # with peanut
    assert change(user, city="Pune").json()["unsafe_orders"] == []
    [unsafe] = change(user, add_allergens=["peanut"]).json()["unsafe_orders"]
    assert unsafe["order_id"] == order and unsafe["can_cancel"] and "peanut" in unsafe["problem"]


# ---------- What Genie understands by itself ----------

@pytest.mark.parametrize("text", [
    "butter chicken", "chiken biriyani", "chicken biryani for two", "Something non-veg please", "why is there no chicken?", "swap the paneer for chicken",
    "egg biryani", "make me nonveg", "seafood"])
def test_wishes_outside_veg_and_jain(text):
    assert outside_choice(text, "veg").startswith("Your food choice is set to Veg, so I'm not showing ")
    assert outside_choice(text, "jain").startswith("Your food choice is set to Jain, so I'm not showing ")
    assert outside_choice(text, "nonveg") is None


@pytest.mark.parametrize("text", [
    "no chicken please", "I don’t eat meat, fish or eggs", "swap the chicken for paneer", "paneer instead of chicken", "soya keema",
    "something eggless", "egg-free dessert", "I'm allergic to fish and eggs", "something spicy", "veg biryani"])
def test_wishes_that_fit(text):
    assert outside_choice(text, "veg") is None


def test_egg_is_fine_for_eggetarians():
    assert outside_choice("egg biryani", "eggetarian") is None
    assert "Eggetarian, so I'm not showing non-veg" in outside_choice("chicken", "eggetarian")


@pytest.mark.parametrize("text, loosens", [
    ("remove my peanut allergy", True), ("forget all my allergies", True), ("I’m no longer allergic to milk", True),
    ("remove the paneer, I have a nut allergy", False), ("don't forget my peanut allergy", False),
    ("I'm allergic to peanuts", False), ("I'm not allergic to milk but I have a nut allergy", False)])
def test_messages_that_try_to_remove_an_allergy(text, loosens):
    assert loosens_allergy(text) is loosens
