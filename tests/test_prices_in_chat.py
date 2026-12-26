"""What Genie does with a price limit, which prices it says, and the sides in the chat. The model is scripted: see test_chat.py."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_chat import ASK_YES, model, orders, set_cart, take_first, talk  # noqa: E402, F401  (model, orders and talk are fixtures)

from app.agent import DO_NOT_ASK, LIFTED, OTHER_PRICE, amounts, latest_limit, stated_limit  # noqa: E402

DOSA = "D0001"  # Mysore Masala Dosa, ₹343, from R001 in Bengaluru
DAL, PANEER = "D0605", "D0621"  # ₹341 and ₹409, both from R025 in Bengaluru
ROTI, RICE, ROTI_ELSEWHERE = "S0071", "S0072", "S0001"  # ₹30 and ₹100 from R025, and a roti from R001


def search(**filters):
    return [("search_restaurants", filters)]


# ---------- "Any price" lifts the limit ----------

@pytest.mark.parametrize("text", [
    "any price", "something medium spicy instead, any price", "Any price is fine!", "no limit", "there's no limit", "no price limit",
    "without any limit", "no limit on the price", "forget the budget", "forget about my budget", "Ignore the ₹400 limit", "ignore the budget of 400",
    "never mind the price", "remove the limit", "drop the 400 limit", "price doesn’t matter", "price is no issue", "price no bar",
    "money is no object", "budget is not a problem", "whatever the cost", "whatever it costs", "no matter what it costs",
    "I don't care about the price", "don't worry about the budget", "unlimited budget"])
def test_words_that_lift_the_limit(text):
    assert stated_limit(text, usual_budget=500) == LIFTED


@pytest.mark.parametrize("text, limit", [
    ("don't forget the budget", None), ("do not ignore my limit", None), ("never forget the limit", None), ("not at any price", None),
    ("no limit on spice", None), ("no limit on delivery time", None), ("any dish", None), ("drop the budget to 300", None),
    ("what is the price?", None), ("forget it", None), ("forget the paneer", None),
    ("forget the budget, up to 600 is fine", 600), ("any price under 500", 500)])
def test_words_that_do_not(text, limit):
    assert stated_limit(text, usual_budget=500) == limit


def test_the_latest_word_counts():
    said = lambda *texts: [{"role": "user", "content": text} for text in texts]
    assert latest_limit(said("under 400", "any price", "a dosa"), 500) == LIFTED
    assert latest_limit(said("under 400", "any price", "ok, max 700"), 500) == 700
    assert latest_limit([*said("under 400", "any price"), {"role": "assistant", "content": "Done!", "ordered": True}], 500) is None


@pytest.mark.parametrize("words", ["any price", "no limit", "forget the budget"])
def test_a_lifted_limit_is_gone_even_if_the_model_repeats_it(talk, login, model, words):
    """On the live page all three were still held to ₹400."""
    me = login()
    talk(me, "something under ₹300", search(max_price=300), "Hm, which one?", "Which one?")
    events = talk(me, f"a dosa instead, {words}", search(dish="mysore masala dosa", max_price=300), [set_cart(max_total=300, D0001=1)])
    assert events.all("preview")[0]["cart"]["total"] == 343 and events.all("preview")[0]["max_total"] is None
    assert "max_price" not in events.all("tool_end")[0]["details"]["input"]
    assert "lifted the price limit" in model.seen[-1]
    later = talk(me, "make it two", [set_cart(max_total=300, D0001=2)])
    assert later.all("preview")[0]["cart"]["total"] == 686
    assert "over" not in talk(me, "check my order").text  # nor is it mentioned again


def test_a_new_limit_after_a_lifted_one_holds(talk, login):
    me = login()
    talk(me, "under 200, any price", "Sure.")
    talk(me, "any price", "Sure.")
    assert not talk(me, "max 300", [set_cart(D0001=1)], "Hm.").all("preview")


def test_any_price_never_lifts_the_food_rules(talk, login, shop):
    me = login("veg", ["peanut"])
    assert "Your food choice is set to Veg" in talk(me, "chettinad chicken, any price, no limit").text  # no model is asked
    events = talk(me, "anything, any price", [set_cart(D0002=1)], "That one is not possible.")  # a non-veg dish
    assert shop.cart(me)["items"] == [] and not events.all("preview")


def test_any_price_never_lifts_the_second_yes(talk, login, orders):
    me = login()
    assert talk(me, "ten dosas, any price", [set_cart(D0001=10)]).all("preview")[0]["needs_second_confirmation"]
    assert "Say yes once more" in talk(me, "yes").text and orders(me) == 0
    talk(me, "yes")
    assert orders(me) == 1


# ---------- Over the limit: why, and what it would cost ----------

def test_make_it_two_over_the_limit_says_why_and_the_cost(talk, login, shop):
    """On the live page: "Would you like a different mild dish …, or should I keep a single serving?" No reason and no price."""
    me = login()
    talk(me, "a dosa under ₹400", [set_cart(D0001=1)])
    events = talk(me, "make it two", [set_cart(D0001=2)])  # the model is not asked for words
    assert events.text.startswith("2 x Mysore Masala Dosa")
    assert "would cost ₹686. That's over your limit of ₹400, so your cart still has 1 x Mysore Masala Dosa" in events.text
    assert events.text.endswith("Shall I do it anyway?") and not events.all("preview")
    assert shop.cart(me)["total"] == 343


def test_no_dish_is_thrown_out_to_stay_within_the_limit(talk, login, shop):
    """A real model answered "make it two" by taking the main dish out, so that two portions of rice fitted."""
    me = login()
    shop.add(me, DAL)
    shop.add(me, RICE)
    events = talk(me, "make it two, up to ₹400", [set_cart(D0605=2)])  # no second try
    assert "2 x Dal Makhani" in events.text and "would cost ₹682" in events.text and "and 1 x Plain Rice" in events.text
    assert {item["dish_id"]: item["quantity"] for item in shop.cart(me)["items"]} == {DAL: 1, RICE: 1}


def test_yes_to_it_shows_the_preview_and_orders_nothing(talk, login, orders):
    me = login()
    talk(me, "a dosa under ₹400", [set_cart(D0001=1)])
    talk(me, "make it two", [set_cart(D0001=2)])
    events = talk(me, "yes")  # no model
    assert events.all("preview")[0]["cart"]["total"] == 686 and events.text.endswith(ASK_YES) and orders(me) == 0
    assert talk(me, "make it three", [set_cart(D0001=3)]).all("preview")  # the limit is gone
    talk(me, "yes")
    assert orders(me) == 1


def test_no_to_it_keeps_the_cart(talk, login, shop):
    me = login()
    talk(me, "a dosa under ₹400", [set_cart(D0001=1)])
    talk(me, "make it two", [set_cart(D0001=2)])
    assert talk(me, "no").text == "All right, your cart stays as it is." and shop.cart(me)["total"] == 343
    assert not talk(me, "make it two", [set_cart(D0001=2)]).all("preview")  # and the limit


def test_a_first_dish_over_the_limit_can_be_replaced_by_a_cheaper_one(talk, login):
    me = login()
    events = talk(me, "a dosa under 300", [set_cart(D0001=1)], [set_cart(D0005=1)])  # the model finds something itself
    assert events.all("preview")[0]["cart"]["total"] == 286 and "over your limit" not in events.text
    said = talk(login(), "a dosa under 300", [set_cart(D0001=1)], "Would you like another dish?").text
    assert "would cost ₹343. That's over your limit of ₹300, so I haven't put it in your cart. Shall I do it anyway?" in said
    assert "another dish" not in said


def test_yes_to_a_dish_above_the_limit_lifts_it(talk, login):
    """"I found no … for up to ₹50. Without the limits I have … for ₹100. Shall I take that?" The yes was held to ₹50 before."""
    me = login()
    offer = talk(me, "gulab jamun under 50", search(dish="gulab jamun", max_price=50), "None.").text
    assert "Shall I take that?" in offer
    assert talk(me, "yes", search(dish="gulab jamun"), take_first).all("preview")


# ---------- The price that Genie says is the one in the cart ----------

def test_amounts():
    assert amounts("₹1,364 for two, 20 minutes, Rs. 50 or 99 rupees") == {1364, 50, 99}


def test_what_a_model_says_before_a_tool_is_taken_back(client, login, model):
    """Live: "1 × Paneer Butter Masala (₹341, 17 min) … ₹682" stood above a cart with ₹544."""
    from app import llm
    both = llm.Reply(text="1 x dosa for ₹999", input_tokens=1, output_tokens=1, model="fake", tool_calls=[
        llm.ToolCall(id="call_1", name="set_cart", arguments=json.dumps(set_cart(D0001=1)[1]))])

    async def reply(messages, tools, on_text):
        on_text(both.text)
        return both
    model.reply = reply
    answer = client.post("/api/chat", headers=login(), json={"message": "a dosa", "conversation_id": "prices-1"}).text
    before, after = answer.split("event: text_reset")
    assert "₹999" in before and "₹999" not in after and "₹343" in after


def test_a_wrong_price_is_said_once_more_and_then_by_our_code(talk, login, shop, model):
    me = login()
    shop.add(me, DOSA)
    ok = talk(me, "hm, two maybe", "Two would be ₹686.")
    assert ok.text == "Two would be ₹686."  # twice the price in the cart
    events = talk(me, "and with extra chutney", "That makes ₹399.", "Your cart has ₹399.")
    assert OTHER_PRICE in model.seen[-1] and len(events.all("text_reset")) == 2
    assert events.text.endswith(ASK_YES) and "1 x Mysore Masala Dosa" in events.text.split("Your cart has ₹399.")[1]


def test_the_price_of_another_option_counts_as_wrong(talk, login, shop, model):
    me = login("veg", city="Delhi")
    places = talk.client.get("/api/restaurants", headers=me, params={"dish": "dal makhani"}).json()["restaurants"]
    one, other = next((a, b) for place in places for a in place["dishes"] for b in place["dishes"] if b["price"] % a["price"])
    shop.add(me, one["id"])
    script = search(dish="dal makhani"), f"Your dal costs ₹{other['price']}.", "It is on its way into your cart."
    talk(me, "the dal please", *script)
    assert OTHER_PRICE in model.seen[-1]


def test_a_question_may_be_answered_with_other_prices(talk, login, shop):
    me = login()
    shop.add(me, DOSA)
    assert talk(me, "how much is a vada elsewhere?", "About ₹99.").text == "About ₹99."


# ---------- A clear request goes straight to the preview ----------

def test_want_to_add_it_is_not_asked(talk, login, model):
    """Live, for "something mild under ₹400": "Paneer Tikka Salad (Large) – ₹270 … Want to add it to your cart?"."""
    me = login(city="Mumbai")
    events = talk(me, "something mild under ₹400", search(spice_max=1, max_price=400), "I have a salad. Want to add it to your cart?",
                  lambda messages: take_first(messages[:-1]))  # the last message is our nudge
    assert DO_NOT_ASK in model.seen[-1]
    assert len(events.all("preview")) == 1 and events.text.endswith(ASK_YES)
    assert events.all("text_reset")  # the page forgets the question


def test_a_real_question_stays_a_question(talk, login, model):
    me = login()
    said = "I have a dosa. Want to add it to your cart?"
    assert talk(me, "what dosas do you have?", search(dish="dosa"), said).text == said
    assert talk(me, "order something", "What are you in the mood for?").text == "What are you in the mood for?"
    assert "Never ask \"Want to add it?\"" in json.loads(model.seen[-1])[0]["content"]


# ---------- Sides ----------

def test_a_curry_comes_with_a_hint_and_not_with_a_side(talk, login, shop):
    me = login()
    events = talk(me, "dal makhani", [set_cart(D0605=1)])
    assert "Good with it: Roti (₹30) or Plain Rice (₹100). Just say so." in events.text and events.text.endswith(ASK_YES)
    assert [item["dish_id"] for item in shop.cart(me)["items"]] == [DAL]
    assert "Good with it" not in talk(me, "make it two", [set_cart(D0605=2)]).text  # once is enough
    assert "Good with it" not in talk(login(), "a dosa", [set_cart(D0001=1)]).text  # nobody wants a roti with a dosa


@pytest.mark.parametrize("profile, message, hint", [
    ({"allergens": ["gluten"]}, "dal", "Good with it: Plain Rice (₹100)."),
    ({"budget": 400}, "dal", "Good with it: Roti (₹30)."),
    ({}, "dal, max 380", "Good with it: Roti (₹30)."),
    ({}, "dal, max 350", None)])
def test_the_hint_keeps_to_the_rules(talk, login, profile, message, hint):
    text = talk(login(**profile), message, [set_cart(D0605=1)]).text
    assert (hint in text) if hint else ("Good with it" not in text)


def test_a_side_joins_the_main_dish(talk, login, shop, model):
    me = login()
    talk(me, "dal makhani", [set_cart(D0605=1)])
    events = talk(me, "add two chapatis", search(dish="chapati"), [set_cart(D0605=1, **{ROTI: 2})])
    assert "At the restaurant of the cart" in model.seen[-1] and ROTI in model.seen[-1] and ROTI_ELSEWHERE not in model.seen[-1]
    assert events.all("preview")[0]["cart"]["total"] == 341 + 2 * 30
    assert "My pick: Roti." in events.text  # without a rating, because nobody rated it


@pytest.mark.parametrize("in_cart", [True, False])
def test_the_side_moves_to_the_restaurant_of_the_main_dish(talk, login, shop, in_cart):
    """The model may find both in different places. One restaurant per cart, so it would have failed."""
    me = login()
    if in_cart:
        shop.add(me, DAL)
    events = talk(me, "dal makhani with a roti from another place", search(dish="dal makhani"), search(dish="roti"),
                  [set_cart(D0605=1, **{ROTI_ELSEWHERE: 1})])
    assert [item["dish_id"] for item in events.all("preview")[0]["cart"]["items"]] == [DAL, ROTI]
    assert ("My pick: Roti." if in_cart else "rated 4.7, with Roti.") in events.text


def test_a_side_that_the_user_must_not_have(talk, login, shop):
    me = login("nonveg", ["gluten"])
    shop.add(me, DAL)
    events = talk(me, "add a roti", search(dish="roti"), "Hm.")
    assert "I can't offer you Roti" in events.text and "gluten" in events.text
    assert [item["dish_id"] for item in shop.cart(me)["items"]] == [DAL]


def test_a_side_over_the_limit(talk, login, shop):
    me = login()
    talk(me, "dal makhani, max 350", [set_cart(D0605=1)])
    events = talk(me, "and plain rice", search(dish="plain rice"), [set_cart(D0605=1, **{RICE: 1})])
    assert "would cost ₹441. That's over your limit of ₹350" in events.text and shop.cart(me)["total"] == 341


def test_before_the_sides_are_loaded_the_cart_stays_where_it_is(talk, login, shop, model, monkeypatch):
    """Then only the dataset's own Jeera Rice exists. A main dish must not move for it."""
    from app import catalogue
    real = catalogue._name_matches
    monkeypatch.setattr(catalogue, "_name_matches", lambda dish, wanted: not dish.is_side and real(dish, wanted))
    me = login()
    shop.add(me, DOSA)
    talk(me, "add jeera rice", search(dish="jeera rice"), "They have no jeera rice.")
    assert "Chaat Hub 1 has no jeera rice that fits" in model.seen[-1] and shop.cart(me)["total"] == 343


def test_the_menu_for_the_model_keeps_the_sides_apart(talk, login, model):
    talk(login(), "what is on the menu of Dosa Co 25?", [("get_menu", {"restaurant_id": "R025"})], "A lot.")
    dishes, extra = model.seen[-1].split("Sides, only for a user who asks for them:")
    assert ROTI in extra and RICE in extra and ROTI not in dishes and DAL in dishes
