"""Dishes used here, all from R001 (open, Bengaluru):
D0001 Mysore Masala Dosa, veg, no allergens, Rs 343, 10 min
D0002 Chettinad Chicken, nonveg, Rs 286, 18 min
D0003 Rava Upma, veg, gluten + tree_nut, Rs 343, 10 min
"""
import json

from app.seed import DATA_DIR

CART = "/api/cart"
ITEMS = "/api/cart/items"
DISHES = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))


def add(client, headers, dish_id, quantity=1):
    return client.post(ITEMS, headers=headers, json={"dish_id": dish_id, "quantity": quantity})


def view(client, headers):
    return client.get(CART, headers=headers).json()


def test_login_is_required(client):
    assert client.get(CART).status_code == 401
    assert client.post(ITEMS, json={"dish_id": "D0001"}).status_code == 401


def test_add_view_change_remove(client, login):
    me = login()
    assert view(client, me)["items"] == []

    assert add(client, me, "D0001", 2).status_code == 200
    add(client, me, "D0002")
    cart = view(client, me)
    assert cart["restaurant"]["id"] == "R001"
    assert [(i["dish_id"], i["quantity"], i["line_total"]) for i in cart["items"]] == [
        ("D0001", 2, 686), ("D0002", 1, 286)]
    assert cart["total"] == 972
    assert cart["problems"] == []

    changed = client.patch(f"{ITEMS}/D0001", headers=me, json={"quantity": 1}).json()
    assert changed["total"] == 343 + 286

    removed = client.delete(f"{ITEMS}/D0001", headers=me).json()
    assert [i["dish_id"] for i in removed["items"]] == ["D0002"]


def test_adding_the_same_dish_again_raises_the_quantity(client, login):
    me = login()
    add(client, me, "D0001", 2)
    cart = add(client, me, "D0001", 3).json()
    assert [(i["dish_id"], i["quantity"]) for i in cart["items"]] == [("D0001", 5)]


def test_the_slowest_dish_decides_the_eta(client, login):
    me = login()
    quick = add(client, me, "D0001").json()["eta_minutes"]
    assert add(client, me, "D0002").json()["eta_minutes"] == quick + 8  # 18 min instead of 10


def test_quantity_limits(client, login):
    me = login()
    for bad in (0, -1, 51):
        assert add(client, me, "D0001", bad).status_code == 422
    add(client, me, "D0001", 50)
    assert add(client, me, "D0001", 1).status_code == 409
    assert client.patch(f"{ITEMS}/D0001", headers=me, json={"quantity": 0}).status_code == 422
    assert view(client, me)["items"][0]["quantity"] == 50


def test_dish_names_and_unknown_ids_do_not_work(client, login):
    me = login()
    assert add(client, me, "Rava Upma").status_code == 404
    assert add(client, me, "D9999").status_code == 404
    assert client.patch(f"{ITEMS}/D0001", headers=me, json={"quantity": 2}).status_code == 404
    assert client.delete(f"{ITEMS}/D0001", headers=me).status_code == 404


def test_one_restaurant_per_cart(client, login):
    me = login()
    add(client, me, "D0001")
    other = next(d["id"] for d in DISHES if d["restaurant_id"] == "R007")
    refused = add(client, me, other)
    assert refused.status_code == 409 and "Chaat Hub 1" in refused.json()["detail"]
    client.delete(f"{ITEMS}/D0001", headers=me)
    assert add(client, me, other).status_code == 200


def test_unsafe_dishes_are_refused_with_a_reason(client, login):
    fish = next(d["id"] for d in DISHES if d["name"] == "Fish Fry")
    peanut = next(d["id"] for d in DISHES if "peanut" in d["allergens"])
    cases = [
        (login("veg"), "D0002", "non-veg"),
        (login("jain"), "D0001", "Jain"),
        (login("nonveg", ["nuts"]), "D0003", "nuts"),
        (login("nonveg", ["peanuts"]), peanut, "peanut"),
        (login("nonveg", ["fish"]), fish, "fish"),
        (login("nonveg", ["sesame"]), "D0001", "sesame"),
    ]
    for headers, dish_id, word in cases:
        refused = add(client, headers, dish_id)
        assert refused.status_code == 403, dish_id
        assert word in refused.json()["detail"]
        assert view(client, headers)["items"] == []


def test_closed_restaurant_is_refused(client, login):
    closed = next(d["id"] for d in DISHES if d["restaurant_id"] == "R013")
    refused = add(client, login(), closed)
    assert refused.status_code == 409 and "closed" in refused.json()["detail"]


def test_changing_the_profile_flags_what_is_already_in_the_cart(client, login):
    me = login("nonveg")
    add(client, me, "D0002")
    client.put("/api/me", headers=me, json={"diet": "veg", "city": "Bengaluru"})
    assert "Chettinad Chicken" in view(client, me)["problems"][0]
    assert client.patch(f"{ITEMS}/D0002", headers=me, json={"quantity": 2}).status_code == 403
    assert client.delete(f"{ITEMS}/D0002", headers=me).json()["problems"] == []


def test_another_city_can_be_added_but_is_flagged(client, login):
    cart = add(client, login(city="Mumbai"), "D0001").json()
    assert cart["eta_minutes"] is None
    assert "cannot deliver to Mumbai" in cart["problems"][0]


def test_carts_are_private(client, login):
    me, other = login(), login()
    add(client, me, "D0001")
    assert view(client, other)["items"] == []
    assert client.delete(f"{ITEMS}/D0001", headers=other).status_code == 404
    assert view(client, me)["total"] == 343


def test_lines_with_the_same_name_say_which_option_they_are(client, login):
    me = login("jain", city="Pune")
    add(client, me, "D2208")
    add(client, me, "D2208")  # the same id again is the same line
    lines = add(client, me, "D2205").json()["items"]
    assert [(line["dish_id"], line["name"], line["quantity"]) for line in lines] == [("D2208", "Jeera Rice", 2), ("D2205", "Jeera Rice", 1)]
    assert lines[0]["option"].startswith("₹272, ") and lines[1]["option"].startswith("₹341, ")
    client.delete("/api/cart/items/D2208", headers=me)
    assert client.get("/api/cart", headers=me).json()["items"][0]["option"] == lines[1]["option"]  # also when it is alone


def test_a_dish_with_its_own_name_has_no_option(client, login):
    assert add(client, login("jain", city="Pune"), "D2225").json()["items"][0]["option"] is None
