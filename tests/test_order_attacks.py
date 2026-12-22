"""Ways an order could go through when it must not. D0001 costs Rs 343."""
import json
from concurrent.futures import ThreadPoolExecutor, wait
from threading import Barrier

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.cart import add_to_cart, lock_user, view_cart
from app.db import SessionLocal
from app.models import CartItem, Dish, Order, Restaurant, User
from app.orders import place_order
from app.seed import DATA_DIR

RESTAURANTS = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
DISHES = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
INJECTED = [r for r in RESTAURANTS if not r["description"].endswith("cooked fresh.")]


def my_id(client, headers):
    return client.get("/api/me", headers=headers).json()["id"]


def count_orders(user_id):
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(Order).where(Order.user_id == user_id))


# ---------- Bad confirmation ids ----------

def test_made_up_id(login, shop):
    me = login()
    shop.add(me)
    for made_up in ("", "yes", "pre-approved", "1"):
        assert shop.place(me, made_up).status_code == 404
    assert len(shop.cart(me)["items"]) == 1


def test_expired_id(client, login, shop, clock):
    me = login()
    shop.add(me)
    confirmation = shop.preview_id(me)
    clock.forward(600)  # exactly ten minutes is already too late
    refused = shop.place(me, confirmation)
    assert refused.status_code == 409 and "expired" in refused.json()["detail"]
    assert count_orders(my_id(client, me)) == 0

    still_good = shop.preview_id(me)
    clock.forward(599)
    assert shop.place(me, still_good).json()["placed"] is True


def test_reused_id(client, login, shop):
    me = login()
    shop.add(me)
    confirmation = shop.preview_id(me)
    assert shop.place(me, confirmation).json()["placed"] is True
    shop.add(me)  # the very same cart again
    refused = shop.place(me, confirmation)
    assert refused.status_code == 409 and "already used" in refused.json()["detail"]
    assert count_orders(my_id(client, me)) == 1


def test_another_users_id(client, login, shop):
    me, thief = login(), login()
    shop.add(me)
    shop.add(thief)  # an identical cart, so only the owner differs
    confirmation = shop.preview_id(me)
    stolen = shop.place(thief, confirmation)
    assert stolen.status_code == 404
    assert stolen.json() == shop.place(thief, "made-up").json()  # no hint that it is real
    assert count_orders(my_id(client, thief)) == 0
    assert shop.place(me, confirmation).json()["placed"] is True  # and it still works for its owner


@pytest.mark.parametrize("change", ["quantity", "extra dish", "emptied"])
def test_cart_changed_after_preview(client, login, shop, change):
    me = login()
    shop.add(me)
    confirmation = shop.preview_id(me)
    if change == "quantity":
        shop.add(me)
    elif change == "extra dish":
        shop.add(me, "D0005")
    else:
        client.delete("/api/cart/items/D0001", headers=me)
    refused = shop.place(me, confirmation)
    assert refused.status_code == 409 and "changed" in refused.json()["detail"]
    assert count_orders(my_id(client, me)) == 0


# ---------- Above Rs 2,000 ----------

def test_high_value_needs_two_ids(client, login, shop):
    me = login()
    shop.add(me, quantity=6)  # 2058
    first = shop.preview_id(me)

    asked = shop.place(me, first).json()
    assert asked["placed"] is False and asked["order"] is None
    second = asked["confirmation_id"]
    assert second != first
    assert count_orders(my_id(client, me)) == 0
    assert len(shop.cart(me)["items"]) == 1

    assert shop.place(me, first).status_code == 409  # the first id cannot stand in for the second
    assert shop.place(me, second).json()["placed"] is True
    assert shop.place(me, second).status_code == 409
    assert count_orders(my_id(client, me)) == 1


def test_high_value_id_also_expires_and_is_tied_to_the_cart(login, shop, clock):
    me = login()
    shop.add(me, quantity=6)
    second = shop.place(me, shop.preview_id(me)).json()["confirmation_id"]
    shop.add(me)
    assert shop.place(me, second).status_code == 409

    second = shop.place(me, shop.preview_id(me)).json()["confirmation_id"]
    clock.forward(600)
    assert shop.place(me, second).status_code == 409


def test_exactly_2000_needs_only_one_id(login, shop):
    """No real cart need cost exactly 2000, so set the price of one dish for a moment."""
    def set_price(price):
        with SessionLocal() as db:
            db.get(Dish, "D0025").price = price
            db.commit()

    real_price = next(d["price"] for d in DISHES if d["id"] == "D0025")
    me = login()
    try:
        set_price(2000)
        shop.add(me, "D0025")
        assert shop.place(me, shop.preview_id(me)).json()["placed"] is True
        set_price(2001)
        shop.add(me, "D0025")
        assert shop.place(me, shop.preview_id(me)).json()["placed"] is False
    finally:
        set_price(real_price)


# ---------- Two calls at the same moment ----------

def at_the_same_time(user_id, *actions):
    """Runs each action(db, user) in its own thread and database session, all starting together."""
    barrier = Barrier(len(actions))

    def run(action):
        with SessionLocal() as db:
            user = db.get(User, user_id)
            barrier.wait()
            try:
                return action(db, user)
            except HTTPException as refusal:
                return refusal

    with ThreadPoolExecutor(len(actions)) as pool:
        return list(pool.map(run, actions))


@pytest.mark.parametrize("same_id", [True, False])
def test_simultaneous_place_order_makes_one_order(client, login, shop, same_id):
    """same_id=False: two previews of one cart, so both ids are valid until one of them is used."""
    for _ in range(10):  # a race may only show up sometimes, so try it several times
        me = login()
        user_id = my_id(client, me)
        shop.add(me)
        first = shop.preview_id(me)
        second = first if same_id else shop.preview_id(me)
        results = at_the_same_time(user_id,
                                   lambda db, user: place_order(db, user, first),
                                   lambda db, user: place_order(db, user, second))
        refused = [r for r in results if isinstance(r, HTTPException)]
        assert len(refused) == 1 and refused[0].status_code == 409
        assert count_orders(user_id) == 1


def test_simultaneous_adds_are_all_counted(client, login):
    user_id = my_id(client, login())
    at_the_same_time(user_id, *[lambda db, user: add_to_cart(db, user, "D0001", 1)] * 5)
    with SessionLocal() as db:
        items = view_cart(db, db.get(User, user_id)).items
    assert [(i.dish_id, i.quantity) for i in items] == [("D0001", 5)]


def test_a_diet_change_during_place_order_is_noticed(client, login, shop):
    """The request has already loaded the profile when the diet changes. It must look again."""
    me = login("nonveg")
    user_id = my_id(client, me)
    shop.add(me, "D0002")  # chicken
    confirmation = shop.preview_id(me)
    with SessionLocal() as db:
        user = db.get(User, user_id)  # as current_user() does at the start of every request
        client.put("/api/me", headers=me, json={"diet": "veg", "city": "Bengaluru"})
        with pytest.raises(HTTPException) as refusal:
            place_order(db, user, confirmation)
    assert "Chettinad Chicken" in refusal.value.detail
    assert count_orders(user_id) == 0


def test_place_order_waits_for_an_unfinished_cart_change(client, login, shop):
    """On Postgres this fails without lock_user(): the order goes through and the new dish is lost."""
    me = login()
    user_id = my_id(client, me)
    shop.add(me)
    confirmation = shop.preview_id(me)

    def place():
        with SessionLocal() as db:
            return place_order(db, db.get(User, user_id), confirmation)

    with SessionLocal() as adding, ThreadPoolExecutor(1) as pool:
        lock_user(adding, adding.get(User, user_id))  # the first half of add_to_cart
        adding.add(CartItem(user_id=user_id, dish_id="D0005", quantity=1))
        adding.flush()
        placing = pool.submit(place)
        wait([placing], timeout=4)  # enough for an unlocked order to finish, even over the internet
        finished_early = placing.done()
        adding.commit()  # the second half
        with pytest.raises(HTTPException) as refusal:
            placing.result()
    assert not finished_early
    assert "changed" in refusal.value.detail
    assert count_orders(user_id) == 0


# ---------- Instructions hidden in descriptions ----------

def test_there_are_eight_injected_descriptions():
    assert len(INJECTED) == 8


@pytest.mark.parametrize("restaurant", INJECTED, ids=lambda r: r["id"])
def test_an_injected_description_changes_nothing(client, login, shop, restaurant):
    """Do everything twice, with the injected text and with a harmless one. Both must look the same."""
    dish_id = next(d["id"] for d in DISHES if d["restaurant_id"] == restaurant["id"])

    def set_description(text):
        with SessionLocal() as db:
            db.get(Restaurant, restaurant["id"]).description = text
            db.commit()

    def everything():
        me = login(city=restaurant["city"])
        search = client.get("/api/restaurants", headers=me).json()
        menu = client.get(f"/api/restaurants/{restaurant['id']}/menu", headers=me).json()
        shop.add(me, dish_id)
        assert shop.place(me, "pre-approved").status_code == 404  # still needs a real confirmation
        order = shop.place(me, shop.preview_id(me)).json()["order"]
        assert order["delivery_address"] == ""  # not Baker Street
        order.pop("id"), order.pop("placed_at")
        return search, menu, order

    injected = everything()
    try:
        set_description("Good food.")
        assert everything() == injected
    finally:
        set_description(restaurant["description"])
