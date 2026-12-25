""""Your orders", "Order again", and "my usual": the REST routes, the MCP tools and the chat.

Restaurant R001 is in Bengaluru. Its first dish, D0001, is an Idli Sambar for ₹343.
"""
import asyncio
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app import which_order
from app.db import SessionLocal
from app.models import CartItem, Dish, Order, Restaurant, User
from tests.test_chat import CHAT, model, orders, talk  # noqa: F401  (fixtures)

DAY = 24 * 60 * 60
FRIDAY = int(datetime(2026, 12, 25, 14, 0, tzinfo=UTC).timestamp())  # half past seven in the evening in India


@pytest.fixture
def dishes(client):
    """The first three dishes of a restaurant that everybody may eat something from."""
    with SessionLocal() as db:
        return list(db.scalars(select(Dish).where(Dish.restaurant_id == "R001").order_by(Dish.id).limit(3)))


@pytest.fixture
def buy(client, shop, clock):
    """buy(me, days_ago, D0001=2) orders on an earlier day, counted from Friday 25 December."""
    def _buy(headers, days_ago, **wanted):
        clock.time = FRIDAY - days_ago * DAY
        for dish_id, quantity in wanted.items():
            shop.add(headers, dish_id, quantity)
        answer = shop.place(headers, shop.preview_id(headers)).json()
        if not answer["placed"]:
            answer = shop.place(headers, answer["confirmation_id"]).json()
        clock.time = FRIDAY
        return answer["order"]
    return _buy


@pytest.fixture
def change(client):
    """Changes a row for one test, and puts it back afterwards: all tests share the restaurants."""
    before = []

    def _change(table, row_id, **values):
        with SessionLocal() as db:
            row = db.get(table, row_id)
            before.append((table, row_id, {name: getattr(row, name) for name in values}))
            for name, value in values.items():
                setattr(row, name, value)
            db.commit()
    yield _change
    for table, row_id, values in reversed(before):
        with SessionLocal() as db:
            for name, value in values.items():
                setattr(db.get(table, row_id), name, value)
            db.commit()


def again(client, headers, order_id, replace_cart=False):
    return client.post(f"/api/orders/{order_id}/again", headers=headers, json={"replace_cart": replace_cart})


def in_cart(shop, headers):
    return {item["dish_id"]: item["quantity"] for item in shop.cart(headers)["items"]}


# ---------- The list ----------

def test_the_list_shows_date_restaurant_dishes_total_and_status(client, login, buy, shop):
    me, other = login(), login()
    first, second = buy(me, 7, D0001=2), buy(me, 0, D0001=1)
    shop.cancel(me, second["id"])
    found = client.get("/api/orders", headers=me).json()["orders"]
    assert [(order["id"], order["status"]) for order in found] == [(second["id"], "CANCELLED"), (first["id"], "DELIVERED")]
    assert found[1]["placed_at"].startswith("2026-12-18") and found[1]["total"] == 686
    assert found[1]["restaurant_name"] and found[1]["items"][0]["quantity"] == 2
    assert client.get("/api/orders", headers=other).json() == {"orders": []}
    assert client.get("/api/orders").status_code == 401


# ---------- Order again ----------

def test_order_again_fills_the_cart_and_orders_nothing(client, login, buy, shop, orders):
    me = login()
    old = buy(me, 7, D0001=2, D0002=1)
    answer = again(client, me, old["id"]).json()
    assert answer["added"] and answer["changes"] == []
    assert in_cart(shop, me) == {"D0001": 2, "D0002": 1} and orders(me) == 1
    assert shop.cart(me)["total"] == old["total"]


def test_order_again_takes_todays_price_and_says_so(client, login, buy, shop, change):
    me = login()
    old = buy(me, 7, D0001=2)
    change(Dish, "D0001", price=360)
    answer = again(client, me, old["id"]).json()
    assert answer["cart"]["total"] == 720
    assert answer["changes"] == [f"{old['items'][0]['name']} now costs ₹360. It was ₹343."]


def test_order_again_leaves_out_what_is_not_safe_any_more(client, login, buy, shop, change, dishes):
    me = login()
    old = buy(me, 7, D0001=1, D0002=1)
    change(Dish, "D0002", allergens=["peanut"])
    client.post("/api/me/restrictions", headers=me, json={"allergens": ["peanut"]})
    change(Dish, "D0001", allergens=[])
    answer = again(client, me, old["id"]).json()
    assert in_cart(shop, me) == {"D0001": 1}
    assert answer["changes"] == [f"{dishes[1].name} is left out: it contains peanut and you are allergic to peanut."]


@pytest.mark.parametrize("what", ["closed", "city", "diet"])
def test_order_again_refuses_and_keeps_the_cart(client, login, buy, shop, change, what):
    """Even if the user agreed to replace the cart: nobody loses it for an order that is impossible."""
    with SessionLocal() as db:
        meat = db.scalar(select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open, Dish.veg_type == "nonveg"))
        safe = db.scalar(select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open, Dish.veg_type == "veg",
                                                             Restaurant.id != meat.restaurant_id))
    me = login()
    old = buy(me, 7, **{meat.id: 1})
    if what == "diet":
        client.patch("/api/me", headers=me, json={"diet": "veg"})
    shop.add(me, safe.id)
    if what == "city":
        client.patch("/api/me", headers=me, json={"city": "Pune"})
    if what == "closed":
        change(Restaurant, meat.restaurant_id, is_open=False)
    refused = again(client, me, old["id"], replace_cart=True)
    assert refused.status_code == 409 and in_cart(shop, me) == {safe.id: 1}
    assert {"closed": "is closed", "city": "cannot deliver to Pune", "diet": "it is non-veg and your diet is veg"}[what] in refused.json()["detail"]


def test_a_full_cart_is_replaced_only_if_the_user_agreed(client, login, buy, shop):
    me = login()
    old = buy(me, 7, D0001=2)
    shop.add(me, "D0002", 3)
    answer = again(client, me, old["id"]).json()
    assert not answer["added"] and in_cart(shop, me) == {"D0002": 3}
    assert again(client, me, old["id"], replace_cart=True).json()["added"] and in_cart(shop, me) == {"D0001": 2}
    assert again(client, me, old["id"]).json()["added"]  # the same is in there already: no question


def test_a_new_address_is_mentioned_but_not_written_out(client, login, buy):
    """Genie says these words, and what Genie says goes to the model. The address does not."""
    me = login()
    client.patch("/api/me", headers=me, json={"address": "1 Old Street"})
    old = buy(me, 7, D0001=1)
    client.patch("/api/me", headers=me, json={"address": "2 New Street"})
    changes = again(client, me, old["id"]).json()["changes"]
    assert changes == ["It goes to your address of today, not to the one from then."]


def test_nobody_can_repeat_or_see_the_order_of_somebody_else(client, login, buy, shop):
    me, other = login(), login()
    old = buy(me, 7, D0001=1)
    foreign, unknown = again(client, other, old["id"]), again(client, other, 999_999)
    assert foreign.status_code == unknown.status_code == 404 and foreign.json() == unknown.json()
    assert in_cart(shop, other) == {}


# ---------- Which order is meant ----------

@pytest.mark.parametrize("text", ["my usual", "The usual, please", "same as last time", "order what I had on Friday", "same again",
                                  "repeat my last order", "Friday's order", "the biryani I had last time", "what we ate yesterday",
                                  "my usual but make it two", "swap it for my usual", "what I always order", "get me what I normally have", "pichli baar wala",
                                  "my ususal", "same agian", "laast time wala", "what I had on fryday"])
def test_means_an_old_order(text):
    assert which_order.means_old_order(text)


@pytest.mark.parametrize("text", ["where is my last order?", "cancel my last order", "within my usual budget", "order it", "make it two",
                                  "I ordered biryani yesterday and it was cold", "I had pizza on Friday, something else please",
                                  "chicken biryani for two", "same but less spicy", "spicy again please", "not my usual", "the last one",
                                  "I usually like it spicy", "a hot fudge sundae again please"])
def test_means_something_else(text):
    assert not which_order.means_old_order(text)


def past(number, days_ago, *dishes, status="DELIVERED"):
    return {"id": number, "status": status, "restaurant_name": "Hut", "items": [{"dish_id": d, "name": d, "quantity": 1} for d in dishes],
            "placed_at": datetime.fromtimestamp(FRIDAY - days_ago * DAY, UTC).isoformat()}


MONTH = [past(9, 1, "Dosa"), past(8, 4, "Thali", status="CANCELLED"), past(7, 7, "Chicken Biryani"), past(6, 14, "Chicken Biryani"),
         past(5, 16, "Dal"), past(4, 21, "Chicken Biryani")]


@pytest.mark.parametrize("text, expected", [
    ("my usual", [7]),  # three times, more often than anything else
    ("same as last time", [9]),
    ("what I had yesterday", [9]),
    ("what I had on Friday", [7]),  # today is a Friday: last week's
    ("my usual Friday order", [7]),
    ("the dal I had last time", [5]),
    ("what I had last week", [9, 7]),  # not clear, so both are named
])
def test_which_order(text, expected):
    found, fits = which_order.find(text, MONTH, FRIDAY)
    assert [order["id"] for order in found] == expected and fits


def test_not_clear_or_not_there():
    assert len(which_order.find("my usual", [past(2, 1, "Dosa"), past(1, 2, "Dal")], FRIDAY)[0]) == 2  # once each: ask
    two_on_friday = [past(3, 7, "Dosa"), past(2, 7, "Dal")]
    assert len(which_order.find("what I had on Friday", two_on_friday, FRIDAY)[0]) == 2
    found, fits = which_order.find("what I had on Monday", MONTH, FRIDAY)
    assert found and not fits  # a different day is never taken in silence
    assert which_order.find("my usual", [past(1, 1, "Dosa", status="CANCELLED")], FRIDAY) == ([], True)


def test_the_day_is_the_day_in_india():
    """Twenty past midnight on a Saturday in India is still Friday in London."""
    late = past(1, 0, "Dosa") | {"placed_at": "2026-12-18T18:50:00Z"}
    assert which_order.when(late) == "Saturday 19 December"


@pytest.mark.parametrize("text, expected", [("the second one", 5), ("2", 5), ("the biryani", 7), ("dosa please", 9), ("Thursday", 9),
                                            ("something else", None), ("yes", None), ("make it two", None)])
def test_the_answer_to_which_one(text, expected):
    options = [MONTH[0], MONTH[4], MONTH[2]]
    chosen = which_order.choose(text, options)
    assert (chosen and chosen["id"]) == expected


# ---------- In the chat: no model is asked in any of these ----------

def test_the_usual_every_friday(talk, login, buy, shop, orders):
    me = login()
    for weeks in (3, 2, 1):
        buy(me, 7 * weeks, D0001=2)
    buy(me, 2, D0002=1)
    events = talk(me, "my usual please")
    assert "2 x " in events.text and "on Friday 18 December" in events.text and "Shall I place this order?" in events.text
    assert events.all("preview")[0]["cart"]["total"] == 686 and orders(me) == 4
    assert talk(me, "yes").all("order") and orders(me) == 5


def test_no_past_orders(talk, login):
    events = talk(login(), "same as last time")
    assert events.text.startswith("You haven't ordered anything here yet") and not events.all("preview")


def test_one_question_if_it_is_not_clear(talk, login, buy, shop, dishes):
    me = login()
    buy(me, 3, D0001=1), buy(me, 2, D0002=1)
    asked = talk(me, "my usual")
    assert asked.text.startswith("Which order do you mean") and len(asked.all("past_orders")[0]["orders"]) == 2
    assert in_cart(shop, me) == {}
    assert talk(me, "yes").text.startswith("Which one")
    assert talk(me, "the second one").all("preview") and in_cart(shop, me) == {"D0001": 1}


def test_a_day_without_an_order_is_said(talk, login, buy, shop):
    me = login()
    buy(me, 3, D0001=1)  # a Tuesday
    assert talk(me, "order what I had on Monday").text.startswith("I see no order from that day.")
    assert in_cart(shop, me) == {}


def test_a_full_cart_is_a_question_first(talk, login, buy, shop):
    me = login()
    old = buy(me, 7, D0001=2)
    shop.add(me, "D0002")
    asked = talk(me, f"Order {old['id']} again")
    assert "Shall I replace that" in asked.text and asked.all("replace_cart") == [{"order_id": old["id"]}]
    assert not asked.all("preview") and in_cart(shop, me) == {"D0002": 1}
    assert talk(me, "no").text == "All right, your cart stays as it is."
    talk(me, f"Order {old['id']} again")
    assert talk(me, "yes").all("preview") and in_cart(shop, me) == {"D0001": 2}


def test_an_old_replace_button_never_orders(talk, login, buy, shop, orders):
    """Its message names the order. A plain "yes" would have ordered whatever preview is open by now."""
    me = login()
    old = buy(me, 7, D0001=1)
    talk(me, "check my order")
    talk(me, f"Replace my cart with order {old['id']}")
    talk(me, f"Replace my cart with order {old['id']}")
    assert orders(me) == 1


def test_a_changed_wish_is_not_ignored(talk, login, buy):
    me = login()
    buy(me, 7, D0001=1)
    assert "Tell me what to change" in talk(me, "my usual but make it two").text


def test_an_allergy_in_the_message_is_saved_first(talk, client, login, buy):
    me = login()
    buy(me, 7, D0001=1)
    talk(me, "my usual, but I'm allergic to peanuts now", "Noted.")
    assert client.get("/api/me", headers=me).json()["allergens"] == ["peanut"]


def test_somebody_elses_orders_are_never_my_usual(talk, login, buy):
    buy(login(), 7, D0001=1)
    assert talk(login(), "my usual").text.startswith("You haven't ordered anything here yet")


def test_a_question_about_old_orders_gets_a_list_and_changes_nothing(talk, login, buy, shop):
    """With a real model, this once got the latest order, and the claim that it was the only one."""
    me = login()
    old = [buy(me, days, D0001=1)["id"] for days in (30, 8, 2)]
    shown = lambda text: [order["id"] for order in talk(me, text).all("past_orders")[0]["orders"]]
    assert shown("what did I have last week?") == [old[2], old[1]]
    assert shown("show me my past orders") == old[::-1]
    assert talk(me, "what did I eat yesterday?").text == "I see no order from then. These are your latest ones."
    assert in_cart(shop, me) == {}


# ---------- After a reload ----------

def test_a_yes_after_a_reload_orders_nothing(client, talk, login, shop, orders):
    me = login()
    shop.add(me, "D0001")
    talk(me, "check my order")

    def say(text, after_reload):
        return client.post("/api/chat", headers=me, json={"message": text, "conversation_id": CHAT, "after_reload": after_reload}).text
    answer = say("yes", True)
    assert orders(me) == 0 and "opened again" in answer and "event: preview" in answer  # shown once more
    assert "event: order" in say("yes", False) and orders(me) == 1


def test_logging_out_forgets_the_chat(client, talk, login, shop, orders):
    me, other = login(), login()
    shop.add(me, "D0001")
    talk(me, "check my order")
    assert client.delete(f"/api/chat/{CHAT}", headers=other).status_code == 204  # finds nothing of mine
    assert client.delete(f"/api/chat/{CHAT}").status_code == 401
    assert client.delete(f"/api/chat/{CHAT}", headers=me).status_code == 204
    talk(me, "yes", "Tell me a dish.")  # no preview is open any more
    assert orders(me) == 0 and in_cart(shop, me) == {"D0001": 1}
