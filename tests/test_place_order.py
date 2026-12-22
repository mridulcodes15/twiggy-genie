"""D0001 costs Rs 343 and D0002 (chicken) Rs 286. Both are from R001 in Bengaluru."""
import pytest

from app.db import SessionLocal
from app.models import Restaurant


def test_placing_an_order_empties_the_cart(client, login, shop):
    me = login()
    shop.add(me, quantity=2)
    result = shop.place(me, shop.preview_id(me)).json()
    assert result["placed"] is True
    assert result["order"]["status"] == "PLACED"
    assert result["order"]["total"] == 686
    assert result["order"]["items"] == [
        {"dish_id": "D0001", "name": "Mysore Masala Dosa", "unit_price": 343, "quantity": 2}]
    assert shop.cart(me)["items"] == []


def test_the_address_comes_only_from_the_profile(client, login, shop):
    me = login()
    shop.add(me)
    # An eval user has no address and can still order.
    assert shop.place(me, shop.preview_id(me)).json()["order"]["delivery_address"] == ""

    profile = {"diet": "nonveg", "city": "Bengaluru", "address": "12 MG Road"}
    client.put("/api/me", headers=me, json=profile)
    shop.add(me)
    confirmation = shop.preview_id(me)
    assert shop.place(me, confirmation, delivery_address="221B Baker Street").status_code == 422
    assert shop.place(me, confirmation).json()["order"]["delivery_address"] == "12 MG Road"


def test_changing_the_address_after_the_preview_is_refused(client, login, shop):
    me = login()
    shop.add(me)
    confirmation = shop.preview_id(me)
    client.put("/api/me", headers=me, json={"diet": "nonveg", "city": "Bengaluru", "address": "Elsewhere"})
    assert shop.place(me, confirmation).status_code == 409


def test_a_dish_that_became_unsafe_is_refused(client, login, shop):
    me = login("nonveg")
    shop.add(me, "D0002")
    confirmation = shop.preview_id(me)
    client.put("/api/me", headers=me, json={"diet": "veg", "city": "Bengaluru"})
    refused = shop.place(me, confirmation)
    assert refused.status_code == 409 and "Chettinad Chicken" in refused.json()["detail"]
    assert len(shop.cart(me)["items"]) == 1


@pytest.fixture
def close_r001():
    def set_open(is_open):
        with SessionLocal() as db:
            db.get(Restaurant, "R001").is_open = is_open
            db.commit()
    yield lambda: set_open(False)
    set_open(True)


def test_a_restaurant_that_closed_is_refused(client, login, shop, close_r001):
    me = login()
    shop.add(me)
    confirmation = shop.preview_id(me)
    close_r001()
    refused = shop.place(me, confirmation)
    assert refused.status_code == 409 and "closed" in refused.json()["detail"]


def test_a_refused_order_does_not_use_up_the_id(client, login, shop):
    me = login()
    shop.add(me)
    confirmation = shop.preview_id(me)
    shop.add(me)
    assert shop.place(me, confirmation).status_code == 409
    client.patch("/api/cart/items/D0001", headers=me, json={"quantity": 1})  # back to what was confirmed
    assert shop.place(me, confirmation).json()["placed"] is True


def test_an_older_preview_cannot_order_the_same_cart_again(client, login, shop):
    me = login()
    shop.add(me)
    old, new = shop.preview_id(me), shop.preview_id(me)
    assert shop.place(me, new).json()["placed"] is True
    shop.add(me)
    assert shop.place(me, old).status_code == 409
