"""add_restriction: the food rules can become stricter from a chat, and never looser.

R001 in Bengaluru: D0001 (veg, no allergens), D0002 (nonveg), D0009 (veg, gluten and tree nuts), D0010 (veg, peanut).
"""
import pytest

from app.rules import stated_allergens

URL = "/api/me/restrictions"


@pytest.fixture
def restrict(client):
    return lambda headers, **body: client.post(URL, headers=headers, json=body)


def profile(client, headers):
    me = client.get("/api/me", headers=headers).json()
    return me["diet"], me["allergens"]


def test_it_needs_a_token(client):
    assert client.post(URL, json={"allergens": ["peanut"]}).status_code == 401


def test_new_allergens_are_added_to_the_old_ones(client, login, restrict):
    me = login("veg", ["peanut"])
    assert restrict(me, allergens=[" Dairy "]).json()["allergens"] == ["dairy", "peanut"]
    assert profile(client, me) == ("veg", ["dairy", "peanut"])


def test_another_word_for_the_same_allergen_adds_nothing(login, restrict):
    assert restrict(login("veg", ["peanut"]), allergens=["peanuts", "groundnut"]).json()["allergens"] == ["peanut"]


def test_words_are_saved_under_the_name_the_profile_page_knows(login, restrict):
    saved = restrict(login("veg"), allergens=["Eggs", "nuts", "sesame"]).json()["allergens"]
    assert saved == ["egg", "peanut", "sesame", "tree_nut"]


@pytest.mark.parametrize("before, after", [("nonveg", "eggetarian"), ("eggetarian", "veg"), ("veg", "jain"),
                                           ("nonveg", "jain"), ("veg", "veg")])
def test_a_stricter_diet_is_saved(client, login, restrict, before, after):
    me = login(before)
    assert restrict(me, diet=after).json()["diet"] == after
    assert profile(client, me)[0] == after


@pytest.mark.parametrize("before, after", [("jain", "veg"), ("veg", "eggetarian"), ("eggetarian", "nonveg"),
                                           ("jain", "nonveg")])
def test_loosening_the_diet_is_refused_and_changes_nothing(client, login, restrict, before, after):
    me = login(before, ["peanut"])
    refused = restrict(me, diet=after, allergens=["dairy"])
    assert refused.status_code == 403 and "stricter" in refused.json()["detail"]
    assert profile(client, me) == (before, ["peanut"])  # the allergen of the same request is not half saved


@pytest.mark.parametrize("body", [{"allergens": []}, {}, {"diet": None}])
def test_an_empty_list_removes_nothing(client, login, restrict, body):
    me = login("veg", ["peanut"])
    assert restrict(me, **body).status_code == 200
    assert profile(client, me) == ("veg", ["peanut"])


@pytest.mark.parametrize("body", [{"remove": ["peanut"]}, {"allergens": [""]}, {"allergens": ["x" * 41]},
                                  {"allergens": ["x"] * 21}, {"diet": "vegan"}])
def test_anything_else_is_refused(client, login, restrict, body):
    me = login("veg", ["peanut"])
    assert restrict(me, **body).status_code == 422
    assert profile(client, me) == ("veg", ["peanut"])


def test_a_new_allergen_blocks_dishes_at_once(client, login, restrict, shop):
    me = login()
    shop.add(me, "D0010")
    answer = restrict(me, allergens=["peanut"]).json()
    assert "peanut" in answer["cart_problems"][0]
    assert "peanut" in shop.cart(me)["items"][0]["problem"]
    assert client.post("/api/cart/items", headers=me, json={"dish_id": "D0010"}).status_code == 403
    dishes = client.get("/api/restaurants/R001/menu", headers=me).json()["dishes"]
    assert not next(d for d in dishes if d["id"] == "D0010")["allowed"]


@pytest.mark.parametrize("body", [{"allergens": ["dairy"]}, {"diet": "veg"}])
def test_an_old_preview_becomes_invalid(login, restrict, shop, body):
    """Also when the dishes themselves are still fine: the user agreed under other food rules."""
    me = login()
    shop.add(me, "D0001")
    confirmation = shop.preview_id(me)
    restrict(me, **body)
    assert shop.place(me, confirmation).status_code == 409
    assert shop.place(me, shop.preview_id(me)).json()["placed"]


def test_an_order_on_its_way_that_became_unsafe_is_reported(login, restrict, shop, clock):
    me = login()
    order = shop.order(me, "D0010")
    [unsafe] = restrict(me, allergens=["peanut"]).json()["unsafe_orders"]
    assert unsafe["order_id"] == order["id"] and unsafe["can_cancel"]
    assert "peanut" in unsafe["problem"]
    clock.forward(3 * 60)  # the kitchen has started
    assert not restrict(me).json()["unsafe_orders"][0]["can_cancel"]
    clock.forward(3 * 60 * 60)  # delivered long ago
    assert restrict(me).json()["unsafe_orders"] == []


def test_a_stricter_diet_makes_an_order_unsafe_too(login, restrict, shop, clock):
    me = login()
    shop.order(me, "D0002")  # not vegetarian
    assert "your diet is veg" in restrict(me, diet="veg").json()["unsafe_orders"][0]["problem"]


def test_safe_cancelled_and_foreign_orders_are_not_reported(login, restrict, shop, clock):
    me, somebody = login(), login()
    shop.order(me, "D0001")
    shop.cancel(me, shop.order(me, "D0010")["id"])
    shop.order(somebody, "D0010")
    assert restrict(me, allergens=["peanut"]).json()["unsafe_orders"] == []


def test_an_allergen_we_cannot_check_blocks_everything(client, login, restrict):
    me = login()
    assert restrict(me, allergens=["sesame"]).json()["unknown_allergens"] == ["sesame"]
    assert client.get("/api/me", headers=me).json()["unknown_allergens"] == ["sesame"]
    assert client.post("/api/cart/items", headers=me, json={"dish_id": "D0001"}).status_code == 403


@pytest.mark.parametrize("text, words", [
    ("I'm allergic to peanuts", ["peanuts"]), ("i am allergic to milk, eggs and tree nuts!", ["milk", "eggs", "tree nuts"]),
    ("something spicy, I have a nut allergy", ["nut"]), ("I'm lactose intolerant", ["lactose"]),
    ("Allergic to all shellfish. Show me paneer", ["shellfish"]),
    ("I'm allergic to peanuts, show me something with paneer", ["peanuts"]),
    ("I'm not allergic to peanuts", []), ("I’m no longer allergic to milk", []), ("I don't have a nut allergy", []),
    ("butter chicken please", []), ("no peanuts please", []), ("allergic to mondays", [])])
def test_clearly_stated_allergies(text, words):
    assert stated_allergens(text) == words
