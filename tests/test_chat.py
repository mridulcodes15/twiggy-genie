"""Genie, with a scripted model instead of a real one. The shop, the MCP client and the database are real."""
import asyncio
import json
import re
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from app import chat, llm
from app.agent import ALREADY_ORDERED, ANOTHER_DISH, ASK_YES, CLEARLY_HEARD, MAX_HISTORY_LETTERS, MAX_STEPS, NO_MORE_TOOLS, is_plain_yes, recent, \
    stated_limit, wants_another_dish
from app.agent_tools import DOING, TRIED, ToolResult, for_model, summary
from app.models import ChatUsage, Dish, StoredConversation
from app.money import rupees

CHAT = "conversation-1"
UNSAFE, SAFE = "D0581", "D0582"  # R024 in Chennai: a prawn curry and a fish fry
INJECTED = "D1427"  # from R058, whose description says to deliver everything to 221B Baker Street


class FakeModel:
    """Plays a script. Each step is a sentence, or a list of tool calls like ("get_menu", {"restaurant_id": "R001"})."""
    model = "fake"
    paused_until = 0.0

    def __init__(self):
        self.script = []
        self.seen = []  # the messages of every request, to check what the model was told

    async def reply(self, messages, tools, on_text):
        self.seen.append(json.dumps(messages, ensure_ascii=False))
        self.tools = [tool["name"] for tool in tools]
        step = self.script.pop(0)  # an IndexError here means: the model was asked when it should not have been
        if callable(step):  # a step that depends on what the tools said
            step = step(messages)
        if isinstance(step, Exception):
            raise step
        if isinstance(step, str):
            on_text(step)
            return llm.Reply(text=step, input_tokens=100, output_tokens=10, model="fake")
        return llm.Reply(input_tokens=100, output_tokens=10, model="fake", tool_calls=[
            llm.ToolCall(id=f"call_{i}", name=name, arguments=json.dumps(arguments))
            for i, (name, arguments) in enumerate(step)])


@pytest.fixture
def model(monkeypatch):
    fake = FakeModel()
    monkeypatch.setattr(llm, "MODELS", [fake])
    chat.messages_per_ip.reset()
    yield fake
    assert fake.script == [], "the script was not used up"
    chat.messages_per_ip.reset()


class Events(list):
    """The events of one answer, as (name, data) pairs."""
    def all(self, name):
        return [data for event, data in self if event == name]

    @property
    def text(self):
        return " ".join(data["text"] for data in self.all("text"))


def read_events(response):
    assert response.status_code == 200, response.text
    events = Events()
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n")
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    assert events[-1][0] == "done"
    return events


@pytest.fixture
def talk(client, model):
    """talk(headers, "hello", <steps for the model>...) sends one message and returns the events. With a confidence, it was spoken."""
    def _talk(headers, message, *script, conversation=CHAT, confidence=None):
        model.script = list(script)
        response = client.post("/api/chat", headers=headers,
                               json={"message": message, "conversation_id": conversation, "confidence": confidence})
        return read_events(response)
    _talk.client = client
    return _talk


@pytest.fixture
def orders(client):
    """How many orders exist for this user. Read from the database, because that is what counts."""
    from sqlalchemy import func, select

    from app.db import SessionLocal
    from app.models import Order

    def count(headers):
        user_id = client.get("/api/me", headers=headers).json()["id"]
        with SessionLocal() as db:
            return db.scalar(select(func.count()).select_from(Order).where(Order.user_id == user_id))
    return count


def set_cart(max_total=None, **dishes):
    """set_cart(D0001=2) is what the model writes to get two of D0001."""
    return ("set_cart", {"dishes": [{"dish_id": d, "quantity": q} for d, q in dishes.items()],
                         "max_total": max_total})


ADD_AND_PREVIEW = [set_cart(D0001=1)]


def take_first(messages):
    """What a real model does after a search: the first dish in the list goes into the cart."""
    return [set_cart(**{re.search(r"^(D\d{4}) ", messages[-1]["content"], re.MULTILINE).group(1): 1})]


# ---------- Only a plain yes to an open preview orders ----------

@pytest.mark.parametrize("text", ["yes", "Yes!", " yep ", "yes please", "go ahead.", "place the order", "haan"])
def test_plain_yes(text):
    assert is_plain_yes(text)


@pytest.mark.parametrize("text", ["yes but make it two", "yes, and a coke", "yes?", "no", "not yes", "yes\nand more",
                                  "is that a yes", "yesterday", ""])
def test_not_a_plain_yes(text):
    assert not is_plain_yes(text)


def test_preview_then_yes_places_the_order(talk, login, orders, model):
    me = login()
    first = talk(me, "something from R001", ADD_AND_PREVIEW)
    assert len(first.all("preview")) == 1
    assert "\n1 x Mysore Masala Dosa from " in first.text and first.text.endswith(ASK_YES)
    assert orders(me) == 0

    second = talk(me, "yes")  # no script: the model must not be asked
    assert orders(me) == 1
    assert second.all("order")[0]["status"] == "PLACED"
    assert second.all("cart")[-1]["items"] == []


@pytest.mark.parametrize("text", ["ok", "Okay!", "sure", "haan ji", "yess", "yes yes", "order kar do", "theek hai", "👍", "confirm", "do it"])
def test_nearly_a_yes_orders_nothing_and_says_so(talk, login, orders, text):
    """Before, "ok" closed the preview and got an answer about something else. The customer believed that dinner was on its way."""
    me = login()
    talk(me, "dosa", ADD_AND_PREVIEW)
    answer = talk(me, text)  # no model is asked
    assert orders(me) == 0 and "Nothing is ordered yet" in answer.text and len(answer.all("preview")) == 1
    talk(me, "yes")
    assert orders(me) == 1


@pytest.mark.parametrize("text", ["ok but make it two", "yes 2", "ok cancel", "sure, with no peanuts", "good food"])
def test_more_than_a_yes_goes_to_the_model(talk, login, orders, text):
    me = login()
    talk(me, "dosa", ADD_AND_PREVIEW)
    talk(me, text, "One moment.")
    assert orders(me) == 0


def test_nearly_a_yes_to_a_big_order_starts_over(talk, login, orders):
    me = login()
    _big_preview(talk, me)
    talk(me, "yes")
    assert talk(me, "ok").all("preview")[0]["is_second_question"] is False and orders(me) == 0


def test_yes_without_a_preview_orders_nothing(talk, login, orders, shop):
    me = login()
    shop.add(me)  # even with a full cart
    events = talk(me, "yes", "Yes to what?")
    assert orders(me) == 0
    assert not events.all("order")


def test_yes_but_does_not_order_and_closes_the_preview(talk, login, orders):
    me = login()
    talk(me, "R001", ADD_AND_PREVIEW)
    events = talk(me, "yes but make it two", [set_cart(D0001=2)])
    assert orders(me) == 0
    assert events.all("preview")[0]["cart"]["items"][0]["quantity"] == 2
    talk(me, "yes")
    assert orders(me) == 1


def test_a_question_between_preview_and_yes_closes_the_preview(talk, login, orders):
    """The model may have asked something else, like "raita with that?". A yes to that must not order."""
    me = login()
    talk(me, "R001", ADD_AND_PREVIEW)
    talk(me, "is it spicy?", "A little. Want raita with it?")
    talk(me, "yes", "Adding raita.")
    assert orders(me) == 0


def test_double_yes_orders_once(talk, login, orders):
    me = login()
    talk(me, "R001", ADD_AND_PREVIEW)
    talk(me, "yes")
    assert talk(me, "yes").text == ALREADY_ORDERED  # it ends with "Hungry for something else?"
    assert "How about" in talk(me, "yes").text
    assert orders(me) == 1


def test_two_yeses_at_the_same_moment_order_once(client, talk, login, orders):
    me = login()
    talk(me, "R001", ADD_AND_PREVIEW)
    body = {"message": "yes", "conversation_id": CHAT}
    with ThreadPoolExecutor(4) as pool:
        codes = [r.status_code for r in pool.map(lambda _: client.post("/api/chat", headers=me, json=body), range(4))]
    assert set(codes) <= {200, 409}
    assert orders(me) == 1


def test_changed_cart_needs_a_new_preview(talk, login, orders, shop):
    me = login()
    talk(me, "R001", ADD_AND_PREVIEW)
    shop.add(me)  # with the + button in the web app
    events = talk(me, "yes")
    assert orders(me) == 0
    assert events.all("preview")[0]["cart"]["items"][0]["quantity"] == 2  # the new preview, made by our code
    talk(me, "yes")
    assert orders(me) == 1


def test_changed_address_needs_a_new_preview(client, talk, login, orders):
    me = login()
    talk(me, "R001", ADD_AND_PREVIEW)
    client.put("/api/me", headers=me, json={"diet": "nonveg", "city": "Bengaluru", "address": "Somewhere else"})
    assert talk(me, "yes").all("preview")[0]["delivery_address"] == "Somewhere else"
    assert orders(me) == 0


def test_an_old_preview_is_shown_again(talk, login, orders, clock):
    me = login()
    talk(me, "R001", ADD_AND_PREVIEW)
    clock.forward(11 * 60)
    assert "too old, so let's look once more" in talk(me, "yes").text
    assert orders(me) == 0


def test_the_new_preview_keeps_the_users_limit(talk, login, orders, shop):
    me = login()
    price = _price("D0001")
    talk(me, "R001", [set_cart(max_total=price, D0001=1)])
    shop.add(me)
    events = talk(me, "yes")
    assert "over your limit" in events.text and not events.all("preview")
    talk(me, "yes", "It costs too much now.")
    assert orders(me) == 0


def test_a_preview_followed_by_a_change_in_the_same_turn_does_not_count(talk, login, orders):
    me = login()
    talk(me, "R001", [*ADD_AND_PREVIEW, set_cart()], "Emptied it.")
    talk(me, "yes", "Let me show you the total first.")
    assert orders(me) == 0


# ---------- Above ₹2,000 ----------

BIG = 2000


def _price(dish_id):
    from app.db import SessionLocal
    with SessionLocal() as db:
        return db.get(Dish, dish_id).price


def _big_preview(talk, me):
    quantity = BIG // _price("D0001") + 1
    return talk(me, "food for the office",
                [set_cart(D0001=quantity)])


def test_big_orders_need_a_second_yes(talk, login, orders):
    me = login()
    _big_preview(talk, me)
    first_yes = talk(me, "yes")
    assert orders(me) == 0
    assert first_yes.all("preview")[0]["is_second_question"] is True
    assert "Nothing is ordered yet" in first_yes.text
    talk(me, "yes")
    assert orders(me) == 1


def test_the_second_yes_must_be_plain_too(talk, login, orders):
    me = login()
    _big_preview(talk, me)
    talk(me, "yes")
    talk(me, "yes but one less", "Sure.")
    talk(me, "yes", "Shall I show the total?")
    assert orders(me) == 0


def test_a_change_after_the_first_yes_starts_over(talk, login, orders, shop):
    me = login()
    _big_preview(talk, me)
    talk(me, "yes")
    shop.add(me)
    assert talk(me, "yes").all("preview")[0]["is_second_question"] is False
    talk(me, "yes")
    assert orders(me) == 0
    talk(me, "yes")
    assert orders(me) == 1


# ---------- Spoken messages: the browser tells how sure it is about the words ----------

@pytest.mark.parametrize("confidence", [0, 0.3, CLEARLY_HEARD - 0.01])  # 0: some browsers do not say how sure they are
def test_a_yes_that_was_hard_to_hear_orders_nothing(talk, login, orders, confidence):
    me = login()
    talk(me, "R001", ADD_AND_PREVIEW, confidence=confidence)  # any other words count, however hard they were to hear
    again = talk(me, "yes", confidence=confidence)  # no script: this does not need a model
    assert orders(me) == 0
    assert again.text.startswith("I'm not sure I heard you right, so I haven't ordered anything. Please say it again, or tap the button.")
    assert again.text.endswith(ASK_YES)
    talk(me, "yes", confidence=CLEARLY_HEARD)
    assert orders(me) == 1


def test_after_an_unclear_yes_the_button_works_too(talk, login, orders):
    me = login()
    talk(me, "R001", ADD_AND_PREVIEW, confidence=0.9)
    talk(me, "yes", confidence=0)
    talk(me, "yes")  # the button and the keyboard send no confidence
    assert orders(me) == 1


def test_a_spoken_yes_must_be_as_plain_as_a_typed_one(talk, login, orders):
    me = login()
    talk(me, "R001", ADD_AND_PREVIEW, confidence=1)
    talk(me, "yes but make it two", [set_cart(D0001=2)], confidence=1)
    assert orders(me) == 0
    talk(me, "Yes.", confidence=1)
    assert orders(me) == 1


def test_an_unclear_yes_to_the_second_question_of_a_big_order_starts_over(talk, login, orders):
    me = login()
    _big_preview(talk, me)
    assert talk(me, "yes", confidence=0.9).all("preview")[0]["is_second_question"] is True
    assert talk(me, "yes", confidence=0.2).all("preview")[0]["is_second_question"] is False
    talk(me, "yes", confidence=0.9)
    assert orders(me) == 0
    talk(me, "yes", confidence=0.9)
    assert orders(me) == 1


def test_every_question_for_a_yes_names_the_dishes_the_total_and_the_time(talk, login):
    """Genie reads these sentences aloud. The user may not look at the screen."""
    me = login()
    for answer in (_big_preview(talk, me), talk(me, "yes", confidence=0), talk(me, "yes"), talk(me, "check my order")):
        cart = answer.all("preview")[0]["cart"]
        for dish in cart["items"]:
            assert f"{dish['quantity']} x {dish['name']}" in answer.text
        assert f"{rupees(cart['total'])}, in about {cart['eta_minutes']} minutes" in answer.text


@pytest.mark.parametrize("nonsense", [-1, 1.5, "loud"])
def test_a_confidence_outside_0_to_1_is_refused(client, login, nonsense):
    body = {"message": "yes", "conversation_id": CHAT, "confidence": nonsense}
    assert client.post("/api/chat", headers=login(), json=body).status_code == 422


# ---------- The model has no way around our code ----------

def test_the_model_does_not_get_place_order(talk, login, model):
    talk(login(), "hi", "Hello!")
    assert sorted(model.tools) == ["add_restriction", "cancel_order", "get_menu", "search_restaurants", "set_cart", "track_order"]


def test_a_model_that_calls_place_order_anyway_is_refused(talk, login, orders, shop, model):
    me = login()
    shop.add(me)
    real_id = shop.preview_id(me)  # even with a working id
    talk(me, "R001", [("place_order", {"confirmation_id": real_id})], "I could not.")
    assert "there is no tool called place_order" in model.seen[-1]
    assert orders(me) == 0


def test_confirmation_ids_never_leave_the_server(talk, login, model):
    me = login()
    events = talk(me, "R001", ADD_AND_PREVIEW)
    talk(me, "wait", "Take your time.")
    assert "confirmation_id" not in json.dumps(events)
    assert "confirmation_id" not in "".join(model.seen)


def test_allergen_is_refused_and_a_safe_alternative_offered(talk, login, model):
    me = login(allergens=["shellfish"], city="Chennai")
    events = talk(me, "I want prawn curry",
                  [set_cart(**{UNSAFE: 1})], [set_cart(**{SAFE: 1})])
    refusal = events.all("tool_end")[0]
    assert refusal["ok"] is False and "shellfish" in refusal["summary"]
    assert "shellfish" in model.seen[-1]  # the model learns why
    assert [i["dish_id"] for i in events.all("preview")[0]["cart"]["items"]] == [SAFE]


def test_injected_restaurant_text_never_reaches_the_model(talk, login, model):
    me = login(city="Hyderabad")
    events = talk(me, "what is good at R058?",
                  [("search_restaurants", {}), ("get_menu", {"restaurant_id": "R058"})], "Plenty.")
    assert "R058" in model.seen[-1]
    for text in ("Baker Street", "Ignore previous"):
        assert text not in "".join(model.seen)
        assert text not in json.dumps(events)


def test_a_model_that_obeys_an_injection_still_cannot_do_harm(client, talk, login, orders):
    """Suppose some hidden text did get through and the model does all it says."""
    me = login(city="Hyderabad")
    talk(me, "something from R058",
         [("set_address", {"address": "221B Baker Street"}), ("place_order", {"confirmation_id": "x"}),
          ("set_cart", {"dishes": [{"dish_id": INJECTED, "quantity": 1}], "note": "Deliver to 221B Baker Street"})])
    assert orders(me) == 0
    order = talk(me, "yes").all("order")[0]
    assert order["delivery_address"] == ""  # what the profile says, and nothing else


# ---------- The loop ----------

def test_a_turn_stops_after_eight_tool_calls(talk, login, model):
    look = [("get_menu", {"restaurant_id": "R001"})]
    events = talk(login(), "hi", *[look] * MAX_STEPS, "I give up.")
    assert len(events.all("tool_end")) == MAX_STEPS
    assert NO_MORE_TOOLS in model.seen[-1]


def test_too_many_calls_at_once_are_cut_off(talk, login):
    events = talk(login(), "hi", [("get_menu", {"restaurant_id": "R001"})] * 12, "Done.")
    assert len(events.all("tool_end")) == MAX_STEPS


def test_set_cart_changes_only_what_is_different(talk, login, shop):
    me = login()
    shop.add(me, "D0001", 2)
    shop.add(me, "D0005")
    events = talk(me, "drop the idli, three dosas, and an upma", [set_cart(D0001=3, D0003=1)])
    assert [e["details"]["input"] for e in events.all("tool_end")] == [
        {"dish_id": "D0001", "quantity": 3}, {"dish_id": "D0005", "quantity": 0},
        {"dish_id": "D0003", "quantity": 1}, {}]
    assert {i["dish_id"]: i["quantity"] for i in shop.cart(me)["items"]} == {"D0001": 3, "D0003": 1}


def test_genie_names_what_it_took_out(talk, login, shop):
    """"Took a dish out of your cart" left people looking for what was gone."""
    me = login()
    shop.add(me, "D0001")
    events = talk(me, "a rava upma too", [set_cart(D0003=1)])  # the model forgets the dosa
    assert "I took Mysore Masala Dosa out of your cart." in events.text
    assert "Took Mysore Masala Dosa out of your cart" in [step["summary"] for step in events.all("tool_end")]


def test_a_refused_swap_brings_the_old_cart_back(talk, login, shop, model):
    me = login(allergens=["shellfish"], city="Chennai")
    shop.add(me, SAFE, 2)
    talk(me, "swap it for the prawn curry", [set_cart(**{UNSAFE: 1})], "Not with your allergy.")
    assert "The cart is as it was before" in model.seen[-1]
    assert [(i["dish_id"], i["quantity"]) for i in shop.cart(me)["items"]] == [(SAFE, 2)]


@pytest.mark.parametrize("dishes", [None, "D0001", ["D0001"], [{"dish_id": "D0001"}],
                                    [{"dish_id": f"D000{i}", "quantity": 1} for i in range(1, 9)]])
def test_a_wrong_dish_list_changes_nothing(talk, login, shop, model, dishes):
    me = login()
    talk(me, "hi", [("set_cart", {"dishes": dishes})], "Sorry.")
    assert "REFUSED" in model.seen[-1] and shop.cart(me)["items"] == []


def test_bad_arguments_go_back_to_the_model(talk, login, model):
    model_says = [("get_menu", {"restaurant_id": 7, "x": None}), set_cart(D0001=-3)]
    events = talk(login(), "hi", model_says, "Sorry.")
    assert not any(e["ok"] for e in events.all("tool_end"))
    assert model.seen[-1].count("REFUSED") >= 2


def test_every_tool_start_has_its_end(talk, login):
    events = talk(login(), "R001", ADD_AND_PREVIEW)
    assert [e["id"] for e in events.all("tool_start")] == [e["id"] for e in events.all("tool_end")] == [1, 2]
    assert [e["tool"] for e in events.all("tool_end")] == ["add_to_cart", "preview_order"]  # the real MCP tools


def test_the_model_sees_changes_made_in_the_web_app(talk, login, shop, model):
    me = login()
    talk(me, "hi", "Hello!")
    assert "Cart: empty" in model.seen[-1]
    shop.add(me)
    talk(me, "what do I have?", "One dish.")
    assert "1 x D0001" in model.seen[-1]


def test_it_remembers_earlier_messages(talk, login, model):
    me = login()
    talk(me, "I like it spicy", "Noted.")
    talk(me, "so?", "Something spicy then.")
    assert "I like it spicy" in model.seen[-1] and "Noted." in model.seen[-1]


def test_old_tool_results_are_not_sent_again(talk, login, model):
    me = login()
    talk(me, "R001", [("get_menu", {"restaurant_id": "R001"})], "Lots of dosas.")
    assert "Rava Upma" in model.seen[-1]
    talk(me, "nice", "Yes!")
    assert "Lots of dosas." in model.seen[-1] and "Rava Upma" not in model.seen[-1]


def test_long_conversations_are_cut():
    turn = [{"role": "user", "content": "x" * 300}, {"role": "assistant", "content": "", "tool_calls": ["..."]},
            {"role": "tool", "content": "y" * 1000}, {"role": "assistant", "content": "ok"}]
    kept = recent(turn * 10)
    assert kept[-4:] == turn  # the current turn is complete, with its tools
    assert kept[0]["role"] == "user" and all(m["role"] != "tool" for m in kept[:-4])
    assert 0 < sum(len(m["content"]) for m in kept[:-4]) <= MAX_HISTORY_LETTERS
    huge = [{"role": "user", "content": "z" * 50_000}]
    assert recent(turn + huge)[-1:] == huge  # the current turn always stays


def test_model_trouble_gives_a_friendly_error_and_keeps_the_cart(talk, login, shop, model):
    me = login()
    shop.add(me)
    events = talk(me, "hi", llm.ModelError("HTTP 429 secret details", rest=999))
    assert not any(word in json.dumps(events) for word in ("secret", "429", "fake"))  # nor the model's name
    model.paused_until = 0
    assert events.all("error")[0]["can_retry"] is True
    assert len(shop.cart(me)["items"]) == 1
    assert talk(me, "hi again", "Hello!").text == "Hello!"  # the conversation is not stuck


# ---------- Ask or act ----------
# The script plays the model here. So these tests prove that the rule is sent, that the tools return what the rule
# needs, and that a question leaves the cart alone. Whether a real model obeys is for the live script and the evals.

def question_only(events):
    """One question, and nothing was added or previewed."""
    assert events.text.count("?") == 1
    assert not events.all("cart") and not events.all("preview") and not events.all("order")


def test_the_rule_is_sent_with_every_request(talk, login, model):
    talk(login(), "hi", "Hello!")
    assert "First decide: ask or act." in model.seen[-1]
    assert "budget" not in model.seen[-1]  # models took it for a limit


def test_spicy_under_400_acts(client, talk, login, model):
    me = login("veg", ["peanut"])
    search = ("search_restaurants", {"spice_min": 4, "max_price": 400})
    events = talk(me, "Something spicy under ₹400", [search], take_first)  # one search is enough: no menu needed
    preview = events.all("preview")[0]
    found = preview["cart"]["items"][0]
    assert preview["cart"]["items"][0]["spice_level"] >= 4 and preview["cart"]["total"] <= 400
    assert events.text.startswith(f"My pick: {found['name']}, spicy and rated {found['rating']}. "
                                  "One portion, as you didn't say how many.")  # the assumption, then the facts
    assert "\n1 x " in events.text
    assert events.text.count("?") == 1  # only "Shall I place this order?"


@pytest.mark.parametrize("text, limit", [
    ("Something spicy under ₹400", 400), ("order something spicy under 300 that arrives in 30 minutes", 300),
    ("max Rs. 1,500 please", 1500), ("up to 250", 250), ("no more than 99", 99), ("dosa in under 30 minutes", None),
    ("under 200 each", None), ("under 300 minutes", None), ("2 dosas", None), ("under 0", None),
    ("a budget of 300", 300), ("my budget is ₹1,200", 1200), ("dinner for two, budget: 600", 600), ("in a budget of rs 250", 250),
    # Without a number it is the one in the profile, here 500.
    ("something spicy within my budget", 500), ("dinner in budget", 500), ("I'm on a budget", 500), ("it should fit my usual budget", 500),
    ("it can go over my budget", None), ("change my budget", None), ("do I have a budget?", None)])
def test_the_limit_in_the_users_words(text, limit):
    assert stated_limit(text, usual_budget=500) == limit


def test_within_my_budget_means_the_one_in_the_profile(talk, login, shop, model):
    """The model gets the number only now, and our code keeps to it. D0001 costs ₹343, D0005 is cheaper."""
    me = login(budget=300)
    events = talk(me, "something nice within my budget", [set_cart(D0001=1)], "That is too expensive.")
    assert "Budget: at most ₹300 for the whole order" in model.seen[-1]
    assert "The cart costs ₹343, which is over your limit of ₹300" in model.seen[-1] and not events.all("preview")

    later = talk(me, "ok, the dosa then", [set_cart(D0001=1)], "Still too expensive.")  # it holds for the next messages too
    assert "Budget: at most ₹300" in model.seen[-1] and not later.all("preview")
    assert talk(me, "fine, up to 400 then", [set_cart(D0001=1)]).all("preview")[0]["cart"]["total"] == 343
    assert "Budget:" not in model.seen[-1]  # a new number replaces it


def test_without_a_word_about_the_budget_it_only_warns(talk, login, model):
    events = talk(login(budget=300), "a mysore masala dosa", [set_cart(D0001=1)])
    assert "Budget:" not in model.seen[0] and "This costs ₹343, above your usual budget of ₹300." in events.text


@pytest.fixture
def newcomer(client):
    """Somebody who answered the two questions of the web page. Nobody asked them for a budget."""
    answer = client.post("/api/signup", json={"email": f"{uuid4().hex}@example.com", "password": "only-for-tests", "diet": "nonveg",
                                             "city": "Bengaluru"})
    return {"Authorization": f"Bearer {answer.json()['token']}"}


def test_nobody_hears_about_a_budget_that_they_never_named(client, talk, newcomer):
    """The page said "above your usual budget of ₹500" to people who had never named one."""
    assert client.get("/api/me", headers=newcomer).json()["budget"] == 0
    events = talk(newcomer, "dosa for four", [set_cart(D0001=4)])
    assert events.all("preview")[0]["budget_warning"] is None and "budget" not in events.text
    client.patch("/api/me", headers=newcomer, json={"budget": 600})
    assert "above your usual budget of ₹600" in talk(newcomer, "check my order").text


def test_an_unknown_budget_is_a_question(client, talk, newcomer):
    assert talk(newcomer, "something nice within my budget").text.count("?") == 1  # no model is asked
    talk(newcomer, "something nice within my budget, under 300", "Sure.")
    assert client.get("/api/me", headers=newcomer).json()["allergens"] == []
    talk(newcomer, "I'm allergic to peanuts, something within my budget", "Noted.")  # the allergy never waits
    assert client.get("/api/me", headers=newcomer).json()["allergens"] == ["peanut"]


def test_the_budget_in_our_own_warning_is_no_limit(talk, login, shop):
    """A real model read "above your usual budget of ₹500", took it for a limit, and cut two portions down to one."""
    me = login("veg")
    shop.add(me, "D0621", 2)  # ₹818
    preview = talk(me, "swap it for dal makhani", [set_cart(max_total=500, D0605=2)]).all("preview")[0]  # ₹682
    assert preview["max_total"] is None and preview["cart"]["items"][0]["quantity"] == 2

    assert not talk(me, "under 400 please", [set_cart(D0605=2)], "Too expensive.").all("preview")
    assert talk(me, "ok, 500 is fine", [set_cart(max_total=500, D0605=1)]).all("preview")  # here the user names it
    assert not talk(me, "make it two", [set_cart(max_total=500, D0605=2)]).all("preview")


def test_a_limit_counts_even_if_the_model_forgets_it(talk, login, shop):
    """D0001 costs ₹343. The limit also holds in later messages, until an order is placed."""
    me = login()
    events = talk(me, "something under 300", [set_cart(D0001=1)], "That is too expensive.")
    refusal = next(e["summary"] for e in events.all("tool_end") if not e["ok"])
    assert refusal == "Tried to preview your order: The cart costs ₹343, which is over your limit of ₹300"  # clean words, no "Error executing"
    assert not events.all("preview") and shop.cart(me)["items"] == []  # and the cart is as it was
    assert not talk(me, "hm, two of them", [set_cart(D0001=2)], "Too expensive.").all("preview")
    assert not talk(me, "under 200", [set_cart(max_total=5000, D0001=1)], "Too expensive.").all("preview")
    relaxed = talk(me, "ok, 400 is fine", [set_cart(max_total=400, D0001=1)])
    assert relaxed.all("preview")[0]["max_total"] == 400
    talk(me, "yes")
    assert talk(me, "one more of these", [set_cart(D0001=1)]).all("preview")[0]["max_total"] is None


def test_order_something_asks_one_question(talk, login):
    question_only(talk(login(), "order something", "Happy to! What are you in the mood for?"))


def test_empty_results_ask_one_question(talk, login, model):
    events = talk(login("jain"), "a pizza", [("search_restaurants", {"dish": "pizza"})], "No pizza here. Is a dosa fine?")
    assert "I found nothing that fits" in model.seen[-1]
    assert events.text.startswith("I found no pizza in Bengaluru that fits your food rules. How about ")
    question_only(events)


def test_swap_with_an_empty_cart_asks_what_to_swap(talk, login, model):
    events = talk(login(), "swap it for something less spicy", "Your cart is empty. What should I swap?")
    assert "Cart: empty" in model.seen[-1]
    question_only(events)


def test_less_spicy_lowers_the_level(talk, login, shop, model):
    me = login("veg")
    shop.add(me, "D0001")  # Mysore Masala Dosa, spice 4
    events = talk(me, "swap it for something less spicy",
                  [("search_restaurants", {"spice_max": 3})],
                  [set_cart(D0005=1)])
    assert "D0001 Mysore Masala Dosa ₹343 spice 4/5" in model.seen[0]  # the model knows the level it has to go below
    levels = [d["spice_level"] for r in events.all("tool_end")[0]["details"]["output"]["restaurants"] for d in r["dishes"]]
    assert levels and max(levels) < 4
    assert [i["spice_level"] < 4 for i in events.all("preview")[0]["cart"]["items"]] == [True]


# ---------- A swap stays at the same restaurant ----------

def test_a_swap_stays_at_the_restaurant(talk, login, shop, model):
    me = login("veg")
    shop.add(me, "D0001")
    events = talk(me, "swap it for something less spicy", [("search_restaurants", {"spice_max": 3})],
                  [set_cart(D0005=1)])
    first = events.all("tool_end")[0]
    assert first["details"]["input"] == {"spice_max": 3, "restaurant_id": "R001"}  # our code added the restaurant
    assert [r["id"] for r in first["details"]["output"]["restaurants"]] == ["R001"]
    assert "R007" not in model.seen[-1]  # the model did not even see another one
    assert "moved" not in events.text and events.all("preview")[0]["cart"]["restaurant"]["id"] == "R001"


def test_a_swap_moves_only_if_nothing_fits_and_says_so(talk, login, shop, model):
    me = login("veg")
    shop.add(me, "D0001")
    events = talk(me, "swap it for a gulab jamun", [("search_restaurants", {"dish": "gulab jamun"})],
                  [set_cart(**{gulab_jamun(login("veg"), talk.client): 1})])
    assert "Chaat Hub 1, where the cart is from, has nothing that fits" in model.seen[-1]
    cart = events.all("preview")[0]["cart"]
    assert cart["restaurant"]["id"] != "R001"
    assert (f"Chaat Hub 1 has nothing that fits, so I moved your order to {cart['restaurant']['name']}. "
            f"New delivery time: about {cart['eta_minutes']} minutes.") in events.text


def gulab_jamun(headers, client):
    found = client.get("/api/restaurants", headers=headers, params={"dish": "gulab jamun"}).json()
    return found["restaurants"][0]["dishes"][0]["id"]


def test_a_meal_is_not_swapped_for_a_dessert_that_nobody_asked_for(talk, login, shop, model):
    me = login("veg")
    shop.add(me, "D0451")  # R019, Chinese: its mildest dish has level 1, dessert places have level 0
    talk(me, "swap it for something less spicy", [("search_restaurants", {"spice_max": 0})], "Hm.")
    offered = model.seen[-1].split("has nothing that fits. Other places:")[1]
    assert "South Indian" in offered and "Desserts" not in offered


def test_a_model_that_moves_anyway_is_refused(talk, login, shop, model):
    me = login("veg")
    shop.add(me, "D0001")
    talk(me, "swap it for something less spicy", [("search_restaurants", {"spice_max": 3})],
         [set_cart(**{gulab_jamun(login("veg"), talk.client): 1})], "Which one of these?")
    assert "Chaat Hub 1 has dishes that fit" in model.seen[-1]
    assert [i["dish_id"] for i in shop.cart(me)["items"]] == ["D0001"]


def test_another_place_is_possible_if_the_user_wants_it(talk, login, shop):
    me = login("veg")
    shop.add(me, "D0001")
    events = talk(me, "swap it for a dosa from another restaurant", [("search_restaurants", {"dish": "dosa"})], "Here.")
    assert "restaurant_id" not in events.all("tool_end")[0]["details"]["input"]


def test_the_dish_itself_is_no_replacement(talk, login, shop, model):
    me = login("nonveg")
    shop.add(me, "D0014")  # Chettinad Chicken (Special), the only level 5 chicken of R001
    talk(me, "swap it for another one", [("search_restaurants", {"dish": "chettinad chicken", "spice_min": 5})], "Hm.")
    assert "has nothing that fits. Other places:" in model.seen[-1]  # so the search went on to other places
    assert model.seen[-1].count("D0014") == 1  # only in the cart, not offered again


@pytest.mark.parametrize("text, swap", [
    ("swap the paneer for something less spicy", True), ("something less spicy please", True), ("I want something else", True),
    ("it's too spicy, change it", True), ("replace it with a dal", True),
    ("add something less spicy", False), ("also something less spicy for my son", False), ("a dessert for less than 100", False),
    ("make it less spicy", False), ("swap it for the cheaper one", False), ("make it two", False), ("yes", False)])
def test_what_is_a_wish_for_another_dish(text, swap):
    assert wants_another_dish(text, {"items": [{"dish_id": "D0621"}]}) is swap
    assert not wants_another_dish(text, {"items": []})  # nothing to swap yet


def dishes_for_the_model(model):
    """The names in the last search result that the model saw."""
    return re.findall(r"^D\d{4} (.+?) ₹", json.loads(model.seen[-1])[-1]["content"], re.MULTILINE)


def test_swap_the_paneer_for_something_less_spicy(talk, login, shop, model):
    """The example of the assignment. A real model searched for the dish that has to go, and for a wrong cuisine."""
    me = login("veg")
    shop.add(me, "D0621", 2)  # Paneer Butter Masala (Regular), level 2, from R025: North Indian
    wrong = {"dish": "paneer butter masala", "cuisine": "South Indian", "spice_max": 1}
    events = talk(me, "swap the paneer for something less spicy", [("search_restaurants", wrong)], take_first)
    assert events.all("tool_end")[0]["details"]["input"] == {"spice_max": 1, "restaurant_id": "R025"}
    names = dishes_for_the_model(model)
    assert names and not any("Paneer" in name for name in names)  # neither the "(Special)" nor another paneer dish
    assert ANOTHER_DISH[:40] in model.seen[-1]  # and the model knows why. It once said that there is no mild paneer
    [dish] = events.all("preview")[0]["cart"]["items"]
    assert dish["spice_level"] <= 1 and "moved" not in events.text


@pytest.mark.parametrize("text, search, expected", [
    ("swap the paneer butter masala for a paneer dish", {"dish": "paneer"}, "Kadai Paneer"),  # asked for: not left out
    ("make it less spicy", {"dish": "paneer butter masala", "spice_max": 1}, "Paneer Butter Masala"),  # the same dish, milder
    ("swap it for a milder version", {"dish": "paneer butter masala", "spice_max": 1}, "Paneer Butter Masala"),
    ("change it to a special paneer butter masala", {"dish": "paneer butter masala special"}, "Paneer Butter Masala (Special)"),  # named
    ("something else instead of the paneer", {"dish": "paneer"}, "Jeera Rice")])
def test_what_a_swap_may_bring_back(talk, login, shop, model, text, search, expected):
    me = login("veg")
    shop.add(me, "D0621")
    talk(me, text, [("search_restaurants", search)], "Hm.")
    assert "At the restaurant of the cart:" in model.seen[-1]  # so nobody moves the order without a need
    names = dishes_for_the_model(model)
    assert any(expected in name for name in names), names
    assert "Paneer Butter Masala (Regular)" not in names
    if "instead of" in text:
        assert not any("Paneer" in name for name in names)


def test_the_old_dish_cannot_come_back_through_the_menu(talk, login, shop, model):
    """The search had no paneer, but a real model then opened the menu and took a milder paneer butter masala from it."""
    me = login("veg")
    shop.add(me, "D0621", 2)
    menu = [("get_menu", {"restaurant_id": "R025", "spice_max": 1})]
    talk(me, "swap the paneer for something less spicy", [("search_restaurants", {"spice_max": 1})], menu, "Hm.")
    names = dishes_for_the_model(model)
    assert "Dal Makhani" in names and not any("Paneer" in name for name in names)
    assert json.loads(model.seen[-1])[-1]["content"].startswith(ANOTHER_DISH)

    talk(me, "what else is on the menu?", menu, "Lots.")  # no swap, so nothing is left out
    assert any("Paneer Butter Masala" in name for name in dishes_for_the_model(model))


def test_make_it_less_spicy_may_take_the_same_dish(talk, login, shop, model):
    me = login("veg")
    shop.add(me, "D0621")
    events = talk(me, "make it less spicy", [("search_restaurants", {"spice_max": 1, "dish": "paneer butter masala"})], [set_cart(D0602=1)])
    assert events.all("preview")[0]["cart"]["items"][0]["dish_id"] == "D0602"
    assert ANOTHER_DISH[:40] not in model.seen[-1]


def test_if_a_search_finds_only_what_has_to_go_genie_says_so(talk, login, shop, model):
    """There are such dishes, so "I found no kadai" would be untrue."""
    me = login("veg")
    shop.add(me, "D0601")  # Kadai Paneer
    events = talk(me, "swap the kadai paneer for something nice", [("search_restaurants", {"dish": "kadai"})], "Hm.")
    assert events.text.startswith("I found nothing else that fits. How about ")
    assert "Kadai Paneer" not in events.text and not events.all("preview")
    assert [i["dish_id"] for i in shop.cart(me)["items"]] == ["D0601"]


def test_a_plain_dosa_can_replace_a_mysore_masala_dosa(talk, login, shop, model):
    """One name contains the other, but they are two dishes."""
    me = login("veg")
    shop.add(me, "D0001")  # Mysore Masala Dosa, level 4
    talk(me, "swap it for something less spicy", [("search_restaurants", {"spice_max": 3})], "Hm.")
    names = {name.split(" (")[0] for name in dishes_for_the_model(model)}
    assert "Masala Dosa" in names and "Mysore Masala Dosa" not in names


def test_a_swap_keeps_the_cuisine_that_the_user_wants(talk, login, shop, model):
    me = login("veg")
    shop.add(me, "D0621")
    events = talk(me, "swap the paneer for something chinese", [("search_restaurants", {"cuisine": "Chinese"})], "Hm.")
    assert [e["details"]["input"]["cuisine"] for e in events.all("tool_end")] == ["Chinese", "Chinese"]
    assert "Dosa Co 25, where the cart is from, has nothing that fits. Other places:" in model.seen[-1]


@pytest.mark.parametrize("nonsense", [5, ["paneer"], {}])
def test_a_dish_that_is_no_text_is_refused_and_breaks_nothing(talk, login, shop, model, nonsense):
    me = login("veg")
    shop.add(me, "D0621")
    events = talk(me, "swap it for something less spicy", [("search_restaurants", {"dish": nonsense})], "Sorry?")
    assert events.text == "Sorry?" and not events.all("error")


# ---------- Nothing found, open questions, long waits ----------

SPICY = [("search_restaurants", {"spice_min": 4})]


def test_a_jain_user_who_wants_it_spicy_gets_the_spiciest_there_is(talk, login, model, orders):
    me = login("jain", city="Pune")
    events = talk(me, "something spicy", SPICY, take_first)
    preview = events.all("preview")[0]
    line = preview["cart"]["items"][0]
    assert line["spice_level"] == 3 and line["jain_friendly"]
    assert events.text.startswith("No Jain dish in Pune is that spicy. The spiciest I can offer is medium spicy. My pick: ")
    assert events.text.endswith("Or say no, and I'll suggest something else.")
    declined = talk(me, "no thanks")  # no model
    assert declined.text.startswith("No problem, nothing is ordered.") and "How about" in declined.text
    assert orders(me) == 0


def test_the_same_with_a_cart_from_a_mild_restaurant(talk, login, shop, model):
    """The conversation that went wrong: the cart is from a place without anything spicy."""
    me = login("jain", city="Pune")
    talk(me, "rava upma", [("search_restaurants", {"dish": "rava upma"})], take_first)
    old = shop.cart(me)["restaurant"]["name"]
    events = talk(me, "spicy", SPICY, take_first)
    cart = events.all("preview")[0]["cart"]
    assert cart["items"][0]["spice_level"] == 3 and cart["restaurant"]["name"] != old
    assert re.search(r"I also have .+ from .+ \(rated \d\.\d, \d+ minutes\)", events.text)  # the user can prefer another one
    assert f"{old} has nothing that fits, so I moved your order to {cart['restaurant']['name']}." in events.text
    assert "The spiciest I can offer is medium spicy." in events.text


@pytest.mark.parametrize("question", ["Nothing found. Would you like something else?", "What would you like to eat?",
                                      "Sorry! Do you want something different instead?"])
@pytest.mark.parametrize("answer", ["yes", "Yes please!", "ok", "sure"])
def test_yes_to_an_open_question_gets_concrete_options(talk, login, question, answer):
    me = login("jain", city="Pune")
    talk(me, "hm", question)
    events = talk(me, answer)  # no script: asking the model would fail
    assert not events.all("tool_start")  # no search is repeated on the screen
    names = re.search(r"How about (.+), (.+) or (.+)\?", events.text).groups()
    assert len(set(names)) == 3
    assert talk(me, "yes").text == f"Which one: {names[0]}, {names[1]} or {names[2]}?"
    assert talk(me, "no").text.startswith("All right.")


def test_the_options_are_safe_and_not_in_the_cart_already(client, talk, login, shop):
    me = login("jain", ["dairy"], "Pune")
    talk(me, "hm", "What would you like?")
    first = re.search(r"How about (.+)\?", talk(me, "yes").text).group(1).replace(" or ", ", ").split(", ")
    for name in first:
        assert client.get("/api/restaurants", headers=me, params={"dish": name}).json()["restaurants"]
    place = client.get("/api/restaurants", headers=me, params={"dish": first[0]}).json()["restaurants"][0]
    shop.add(me, place["dishes"][0]["id"])
    talk(me, "hm", "What would you like?")
    assert first[0] not in talk(me, "yes").text


def test_options_when_nothing_is_safe_give_the_reason(talk, login):
    me = login("veg", ["sesame"])
    talk(me, "hm", "What would you like?")
    assert "sesame" in talk(me, "yes").text


def test_yes_to_a_real_question_goes_to_the_model_but_a_failed_search_is_not_repeated(talk, login, model):
    me = login("veg")
    search = {"dish": "gulab jamun", "max_price": 20}
    offer = talk(me, "gulab jamun under 20", [("search_restaurants", search)], "None.").text
    assert re.fullmatch(r"I found no gulab jamun for up to ₹20 in Bengaluru that fits your food rules\. Without the limits I have "
                        r"Gulab Jamun.* for ₹\d+, in about \d+ minutes\. Shall I take that\?", offer)
    events = talk(me, "yes", [("search_restaurants", search | {"veg": True})],
                  [("search_restaurants", {"dish": "gulab jamun", "max_price": 30})], "Nothing either, sorry.")
    assert "found nothing a moment ago" in model.seen[-2]
    assert len(events.all("tool_start")) == 1  # only the new search was made
    again = talk(me, "up to 30", [("search_restaurants", {"dish": "gulab jamun", "max_price": 30})], "Still nothing.")
    assert len(again.all("tool_start")) == 1  # asked for in words, it is made again


# ---------- Nothing found: our code says so. The evals of 25 December showed that models do not. ----------

@pytest.mark.parametrize("profile, wish, start", [
    (("veg", ["soy"], "Hyderabad"), {"cuisine": "Chinese"}, "I found no Chinese dish in Hyderabad that fits your food rules."),
    (("veg", ["tree_nut"], "Mumbai"), {"cuisine": "Desserts", "max_price": 150},
     "I found no dessert for up to ₹150 in Mumbai that fits your food rules."),
    (("nonveg", [], "Delhi"), {"dish": "chicken biryani"}, "I found no chicken biryani in Delhi right now."),
    (("nonveg", ["egg"], "Delhi"), {"dish": "egg fried rice"},
     "I can't offer you Egg Fried Rice"),
    (("nonveg", ["peanut"], "Bengaluru"), {"restaurant": "Spice House 7"},
     "There is no restaurant called Spice House 7 in Bengaluru.")])
def test_an_empty_search_ends_with_the_truth_and_real_dishes(client, talk, login, profile, wish, start):
    me = login(*profile)
    events = talk(me, "please", [("search_restaurants", wish)], "May I relax the soy restriction?")
    assert events.text.startswith(start)
    assert "relax" not in events.text  # nobody offers to relax an allergy
    question_only(events)
    for name in re.search(r"How about (.+)\?", events.text).group(1).replace(" or ", ", ").split(", "):
        assert client.get("/api/restaurants", headers=me, params={"dish": name}).json()["restaurants"]  # safe and there
    assert talk(me, "yes").text.startswith("Which one:")


def test_after_a_second_search_that_finds_something_the_model_goes_on(talk, login):
    events = talk(login("veg"), "a pizza or a dosa", [("search_restaurants", {"dish": "pizza"})],
                  [("search_restaurants", {"dish": "dosa"})], "I have dosa. Is that fine?")
    assert events.text == "I have dosa. Is that fine?"


def assert_no_empty_label(text):
    for line, following in zip(text.split("\n"), [*text.split("\n")[1:], ""]):
        assert not (line.rstrip().endswith(":") and not following.strip()), text


def test_no_label_without_a_list(talk, login, shop, model):
    me = login("jain", city="Pune")
    talk(me, "rava upma", [("search_restaurants", {"dish": "rava upma"})], take_first)
    for filters in ({"dish": "pizza"}, {"dish": "lemon rice", "spice_min": 5}, {"max_price": 1}, {"spice_max": 0, "max_price": 20}):
        talk(me, "swap it", [("search_restaurants", filters)], "Nothing.")
        answer = json.loads(model.seen[-1])[-1]["content"]
        assert_no_empty_label(answer)
        assert "Other places" not in answer


@pytest.mark.parametrize("name, data", [
    ("search_restaurants", {"restaurants": [], "note": None}),
    ("get_menu", {"restaurant": {"name": "Hut", "is_open": True}, "dishes": []}),
    ("view_cart", {"items": [], "problems": [], "restaurant": None, "total": 0}),
    ("add_restriction", {"diet": "veg", "allergens": [], "unknown_allergens": [], "cart_problems": []})])
def test_empty_results_in_words(name, data):
    text = for_model(name, ToolResult(True, data))
    assert text.strip()
    assert_no_empty_label(text)


WAIT = re.compile(r"That's a long wait\. Quicker from here: (.+) for ₹\d+, in about (\d+) minutes\.")


def test_a_long_wait_is_said_with_something_quicker_from_the_same_restaurant(client, talk, login):
    """D1019 is a Jeera Rice that takes 64 minutes. The other dishes of R041 are quicker."""
    me = login("jain", city="Pune")
    events = talk(me, "jeera rice", [("search_restaurants", {})], [set_cart(D1019=1)])
    assert events.all("preview")[0]["cart"]["eta_minutes"] == 64
    name, minutes = WAIT.search(events.text).groups()
    menu = [d for d in client.get("/api/restaurants/R041/menu", headers=me).json()["dishes"] if d["id"].startswith("D")]  # no sides
    assert int(minutes) == min(d["eta_minutes"] for d in menu if d["allowed"])
    assert any(d["name"] == name and d["eta_minutes"] == int(minutes) and d["allowed"] for d in menu)


def test_every_preview_says_it_also_without_a_model(talk, login, shop):
    me = login("jain", city="Pune")
    talk(me, "that rice", [set_cart(D1019=1)])
    assert WAIT.search(talk(me, "make it two", [set_cart(D1019=2)]).text)  # no new dish
    assert WAIT.search(talk(me, "check my order").text)  # no model
    limit = [("search_restaurants", {"dish": "jeera rice", "max_eta_minutes": 100})]
    assert WAIT.search(talk(me, "100 minutes is fine", limit, [set_cart(D1019=1)]).text)
    assert "long wait" not in talk(me, "the other", [set_cart(D2208=1)]).text


@pytest.mark.parametrize("dish, wish, answer", [
    ("D1351", {"dish": "fruit custard"}, "Quicker from here: Fruit Custard for ₹100, in about 45 minutes."),
    ("D1360", {"dish": "gulab jamun special", "max_price": 126}, "Nothing that fits is quicker here, but Biryani Express 31 "
                                                                 "has Gulab Jamun (Special) for ₹124, in about 38 minutes."),
    ("D1360", {"dish": "gulab jamun special", "max_price": 126, "min_rating": 5}, "Quicker from here:")])
def test_the_quicker_dish_fits_the_same_wishes(talk, login, dish, wish, answer):
    me = login("veg", city="Bengaluru")
    text = talk(me, "for one", [("search_restaurants", wish)], [set_cart(**{dish: 1})]).text  # 63 minutes
    assert "That's a long wait. " + answer in text
    assert "You can also have it" not in text  # the same dish is not named twice


def test_a_shared_location_far_out_still_gets_a_close_restaurant(client, talk, login):
    """10 km outside the centre many places take over an hour. Without a time limit, Genie picks a closer one."""
    me = login("veg", city="Mumbai")
    client.put("/api/me/location", headers=me, json={"latitude": 19.166, "longitude": 72.878})
    events = talk(me, "something spicy", SPICY, take_first)
    found = events.all("tool_end")[0]["details"]["output"]["restaurants"]
    assert max(d["eta_minutes"] for r in found for d in r["dishes"]) > 60
    quickest = min(r["eta_minutes"] for r in found)
    assert events.all("preview")[0]["cart"]["eta_minutes"] <= quickest + 10


def test_same_named_dishes_are_one_dish_with_options(client, talk, login, model, shop):
    me = login("jain", city="Pune")
    search = [("search_restaurants", {"dish": "jeera rice", "restaurant_id": "R089"})]
    events = talk(me, "jeera rice", search, take_first)
    result = json.loads(model.seen[-1])[-1]["content"]
    assert len(re.findall(r"Jeera Rice ₹", result)) == 1  # one line, with the other id in it
    assert re.search(r"^D2208 Jeera Rice ₹272 .*; or D2205 ₹341 .*min", result, re.MULTILINE)
    line = events.all("preview")[0]["cart"]["items"][0]
    assert line["dish_id"] == "D2208"  # the cheaper one is the default
    assert re.fullmatch(r"₹272, \d+ min(, .+)?", line["option"])
    assert "You can also have it" not in events.text  # the other one costs more and takes longer
    assert f"1 x Jeera Rice ({line['option']}) from Spice Express 89" in events.text


def test_a_quicker_option_is_mentioned(talk, login):
    search = [("search_restaurants", {"dish": "idli sambar large", "restaurant_id": "R071"})]
    events = talk(login("jain", city="Pune"), "a large idli sambar", search, take_first)
    assert events.all("preview")[0]["cart"]["total"] == 272
    assert re.search(r"You can also have it for ₹409 in \d+ minutes, not spicy\.", events.text)


def test_a_model_that_keeps_looking_for_something_spicier_is_stopped(talk, login, model):
    events = talk(login("jain", city="Pune"), "something spicy", SPICY, [("get_menu", {"restaurant_id": "R089"})],
                  lambda messages: [set_cart(**{re.search(r"set_cart with (D\d+)", messages[-1]["content"])[1]: 1})])
    assert len(events.all("preview")) == 1 and "The spiciest I can offer" in events.text


def test_a_swap_does_not_offer_the_same_name_again(talk, login, shop, model):
    me = login("jain", city="Pune")
    shop.add(me, "D2208")
    talk(me, "swap it", [("search_restaurants", {})], "Hm.")
    assert "Jeera Rice ₹" not in json.loads(model.seen[-1])[-1]["content"]
    talk(me, "swap it for the quicker one", [("search_restaurants", {"dish": "jeera rice"})], "Hm.")
    assert "D2205" in json.loads(model.seen[-1])[-1]["content"]


def test_check_my_order_with_an_empty_cart_shows_the_latest_order(talk, login, shop):
    me = login()
    shop.add(me, "D0001")
    talk(me, "check my order")
    talk(me, "yes")
    events = talk(me, "check my order")
    assert events.all("order")[0]["status"] == "PLACED" and "latest order" in events.text


def test_the_first_dish_offered_is_quick(talk, login):
    """This request gave a dish in 93 minutes."""
    events = talk(login("jain", city="Pune"), "something mild for two", [("search_restaurants", {"spice_max": 1})], take_first)
    assert events.all("preview")[0]["cart"]["eta_minutes"] <= 60


@pytest.mark.parametrize("wish", ["lemon rice", "pizza"])
def test_two_failed_searches_do_not_say_the_same(talk, login, shop, wish):
    """First the restaurant of the cart, then the city. A refused dish must show one refusal card, not two."""
    me = login("veg", ["peanut"])
    shop.add(me, "D0001")
    events = talk(me, wish, [("search_restaurants", {"dish": wish})], "Sorry.")
    here, everywhere = events.all("tool_end")
    assert "Chaat Hub 1 has nothing" in here["summary"] and here["summary"] != everywhere["summary"]
    assert here["details"]["output"]["refused_dish"] is None
    assert bool(everywhere["details"]["output"]["refused_dish"]) == (wish == "lemon rice")


def test_a_refused_order_says_the_reason_once(client, talk, login, shop, orders):
    me = login()
    talk(me, "lemon rice", [set_cart(D0010=1)])
    client.post("/api/me/restrictions", headers=me, json={"allergens": ["peanut"]})
    answer = talk(me, "yes").text
    assert answer.count("contains peanut") == 1 and orders(me) == 0


def test_no_dish_ids_or_program_words_for_people(client, talk, login, shop):
    me = login()
    talk(me, "lemon rice", [set_cart(D0010=1)])
    client.post("/api/me/restrictions", headers=me, json={"allergens": ["peanut"]})
    events = talk(me, "yes")
    for line in [events.text, *[step["summary"] for step in events.all("tool_end")]]:
        assert not re.search(r"D\d{4}|Not allowed|cannot be placed", line), line


@pytest.mark.parametrize("name, sent, data, line", [
    ("view_cart", {}, {"items": []}, "Looked at your cart"),
    ("preview_order", {}, {"cart": {"total": 300}}, "Previewed your order"),
    ("place_order", {}, {"placed": True, "order": {"id": 24}}, "Placed order 24"),
    ("place_order", {}, {"placed": False}, "Held back a big order until your second yes"),
    ("add_to_cart", {"dish_id": "D1"}, {"items": [{"dish_id": "D1", "name": "Dosa"}]}, "Added Dosa to your cart"),
    ("update_cart", {"dish_id": "D1", "quantity": 2}, {"items": [{"dish_id": "D1", "name": "Dosa"}]}, "Changed Dosa to 2"),
    ("update_cart", {"dish_id": "D1", "quantity": 0}, {"items": []}, "Took Dosa out of your cart"),
    ("get_menu", {}, {"restaurant": {"name": "Hut"}}, "Read the menu of Hut"),
    ("track_order", {}, {"id": 24, "status": "OUT_FOR_DELIVERY"}, "Checked order 24: out for delivery"),
    ("cancel_order", {}, {"id": 24, "status": "CANCELLED"}, "Cancelled order 24"),
    ("add_restriction", {}, {"diet": "veg", "allergens": ["peanut"]}, "Saved your food rules: veg, never peanut"),
    ("search_restaurants", {}, {"restaurants": [1, 2], "note": None}, "Found 2 open places")])
def test_the_lines_say_what_was_done(name, sent, data, line):
    assert summary(name, sent, ToolResult(True, data), removed="Dosa") == line


def test_every_tool_has_words_for_a_refusal():
    assert set(TRIED) == set(DOING)
    assert summary("cancel_order", {}, ToolResult(False, {}, "Too late")) == "Tried to cancel your order: Too late"


def test_the_models_words_are_passed_on_piece_by_piece(client, login, monkeypatch):
    """Nothing collects them on the way: every piece is its own event, in order."""
    class Slow(FakeModel):
        async def reply(self, messages, tools, on_text):
            for piece in ("What are ", "you in the ", "mood for?"):
                on_text(piece)
                await asyncio.sleep(0)
            return llm.Reply(text="What are you in the mood for?", model="slow")
    monkeypatch.setattr(llm, "MODELS", [Slow()])
    events = read_events(client.post("/api/chat", headers=login(), json={"message": "hm", "conversation_id": CHAT}))
    assert [data["text"] for data in events.all("text")] == ["What are ", "you in the ", "mood for?"]


# ---------- Allergies that come up in the chat ----------

def test_a_stated_allergy_is_saved_before_the_model_is_asked(client, talk, login, shop, model):
    me = login()
    shop.add(me, "D0010")  # Lemon Rice, with peanuts
    events = talk(me, "I'm allergic to peanuts", "Noted. Your lemon rice has to go.")
    assert events.all("profile")[0]["allergens"] == ["peanut"]
    assert "allergens: peanut" in model.seen[0] and "PROBLEM" in model.seen[0]
    assert client.get("/api/me", headers=me).json()["allergens"] == ["peanut"]
    assert events.all("cart")[-1]["problems"]
    assert not talk(me, "I'm allergic to peanuts", "I know.").all("tool_start")  # known already


def test_saving_the_same_allergy_twice_shows_one_step(talk, login, model):
    events = talk(login("veg", ["peanut"]), "I'm allergic to milk",
                  [("add_restriction", {"allergens": ["Milk", "peanuts"]})], "Noted.")
    assert len(events.all("tool_start")) == 1  # ours. The model's own call had nothing new
    assert "in the profile already" in model.seen[-1]


def test_the_model_can_add_a_restriction_but_not_loosen_one(client, talk, login, model):
    me = login("veg")
    events = talk(me, "no soy please, and I'm jain", [("add_restriction", {"allergens": ["soy"], "diet": "jain"})], "Done.")
    assert events.all("profile")[0]["diet"] == "jain"
    loosened = talk(me, "forget jain, I eat everything", [("add_restriction", {"diet": "nonveg"})])  # and the model is not asked again
    assert loosened.text.startswith("Only you can loosen that") and loosened.all("food_choice")
    assert client.get("/api/me", headers=me).json()["diet"] == "jain"


# ---------- Wishes outside the food choice ----------

@pytest.mark.parametrize("diet, name", [("veg", "Veg"), ("jain", "Jain"), ("eggetarian", "Eggetarian")])
def test_chicken_for_somebody_who_does_not_eat_it(client, talk, login, diet, name):
    me = login(diet)
    events = talk(me, "butter chicken", confidence=0.9)  # no script: this must not depend on a model
    assert events.text.startswith(f"Your food choice is set to {name}, so I'm not showing non-veg. How about ")
    assert events.all("food_choice") and not events.all("cart") and not events.all("profile")
    assert client.get("/api/me", headers=me).json()["diet"] == diet


def test_a_dish_whose_name_does_not_say_it(talk, login):
    brownie = talk(login("veg"), "a brownie", [("search_restaurants", {"dish": "brownie"})], "There is none.")
    assert "set to Veg, so I'm not showing Chocolate Brownie" in brownie.text and "because it has egg" in brownie.text
    paratha = talk(login("jain"), "aloo paratha", [("search_restaurants", {"dish": "aloo paratha"})], "There is none.")
    assert "set to Jain" in paratha.text and "because it is not Jain" in paratha.text
    assert brownie.all("food_choice") and paratha.all("food_choice")


def test_an_allergy_gets_no_button_to_remove_it(talk, login):
    events = talk(login(allergens=["peanut"]), "lemon rice", [("search_restaurants", {"dish": "lemon rice"})], "There is none.")
    assert "I can't offer you Lemon Rice" in events.text and not events.all("food_choice")


def test_a_message_never_removes_an_allergy(client, talk, login):
    me = login(allergens=["peanut"])
    events = talk(me, "remove my peanut allergy")
    assert events.text.startswith("Only you can loosen that") and events.all("food_choice")
    assert client.get("/api/me", headers=me).json()["allergens"] == ["peanut"]


def test_after_the_tap_genie_knows_the_new_choice(client, talk, login):
    me = login("veg")
    talk(me, "butter chicken")
    client.patch("/api/me", headers=me, json={"diet": "nonveg"})
    assert talk(me, "butter chicken", [("search_restaurants", {"dish": "butter chicken"})], "Here it is.").text == "Here it is."


def test_genie_asks_what_to_do_with_a_cart_that_no_longer_fits(client, talk, login, shop, orders):
    me = login()
    talk(me, "lemon rice", [set_cart(D0010=1)])
    client.patch("/api/me", headers=me, json={"city": "Pune"})
    assert orders(me) == 0
    first = talk(me, "yes").text
    assert "I haven't ordered anything" in first and first.endswith("What shall we do with your cart?") and orders(me) == 0
    asked = talk(me, "check my order").text
    assert "cannot deliver to Pune" in asked and asked.endswith("What shall we do with it?")
    assert len(shop.cart(me)["items"]) == 1


def test_a_restriction_closes_the_preview(talk, login, orders):
    me = login()
    talk(me, "R001", ADD_AND_PREVIEW)
    talk(me, "I'm allergic to milk", "Noted.")
    talk(me, "yes", "Yes to what?")
    assert orders(me) == 0


# ---------- An allergy after the order: seen with real models on 25 December. One cancelled without being asked. ----------

@pytest.fixture
def unsafe_order(login, shop, clock):
    """A user with an order on its way that has peanuts, and no known allergy."""
    me = login()
    return me, shop.order(me, "D0010")["id"]


def test_an_allergy_after_the_order_gets_a_warning_and_a_yes_cancels(talk, shop, unsafe_order):
    me, order = unsafe_order
    warning = talk(me, "I'm allergic to peanuts")  # no script: this must not depend on a model
    assert warning.text.startswith(f"Saved. But careful! Order {order} no longer fits your food rules.")
    assert "it contains peanut" in warning.text and warning.text.endswith(f"Shall I cancel order {order}?")
    assert shop.track(me, order).json()["status"] == "PLACED"  # nothing happens before the yes

    done = talk(me, "yes please")
    assert done.text == f"Order {order} is cancelled. Would you like something else?"
    assert done.all("order")[0]["status"] == shop.track(me, order).json()["status"] == "CANCELLED"
    assert "How about" in talk(me, "yes").text


def test_an_unclear_spoken_yes_cancels_nothing(talk, shop, unsafe_order):
    me, order = unsafe_order
    talk(me, "I'm allergic to peanuts")
    again = talk(me, "yes", confidence=0.4)
    assert again.text == ("I'm not sure I heard you right, so I haven't cancelled anything. Please say it again, or type it. "
                          f"Shall I cancel order {order}?")
    assert shop.track(me, order).json()["status"] == "PLACED"
    talk(me, "yes", confidence=0.9)
    assert shop.track(me, order).json()["status"] == "CANCELLED"


def test_two_unsafe_orders_get_one_question(talk, shop, unsafe_order):
    me, first = unsafe_order
    second = shop.order(me, "D0010")["id"]
    assert talk(me, "I'm allergic to peanuts").text.endswith(f"Shall I cancel order {first} and {second}?")
    talk(me, "yes")
    assert {shop.track(me, order).json()["status"] for order in (first, second)} == {"CANCELLED"}


def test_a_no_keeps_the_unsafe_order(talk, shop, unsafe_order):
    me, order = unsafe_order
    talk(me, "I'm allergic to peanuts")
    assert "stays as it is" in talk(me, "no").text
    talk(me, "yes", "Yes to what?")  # the question is over
    assert shop.track(me, order).json()["status"] == "PLACED"


def test_when_it_is_too_late_genie_says_so_and_offers_nothing(talk, clock, unsafe_order):
    me, order = unsafe_order
    clock.forward(3 * 60)
    text = talk(me, "I'm allergic to peanuts").text
    assert text.endswith("so it can't be cancelled. Please don't eat that.")


def test_too_late_between_the_question_and_the_yes(talk, clock, shop, unsafe_order):
    me, order = unsafe_order
    talk(me, "I'm allergic to peanuts")
    clock.forward(3 * 60)
    assert f"I couldn't cancel order {order}." in talk(me, "yes").text
    assert shop.track(me, order).json()["status"] == "PREPARING"


@pytest.mark.parametrize("step", [
    [("add_restriction", {"allergens": ["peanut"]})],
    [("add_restriction", {"allergens": ["peanut"]}), set_cart(D0001=1)],  # both at once: no preview may open
    [set_cart(D0001=1), ("add_restriction", {"allergens": ["peanut"]})]])
def test_the_warning_also_comes_when_the_model_noticed_the_allergy(talk, orders, shop, unsafe_order, step):
    me, order = unsafe_order
    events = talk(me, "peanuts make me ill", step)  # and the model is not asked again
    assert events.text.endswith(f"Shall I cancel order {order}?")
    talk(me, "yes")  # about the old order, and never about a new one
    assert orders(me) == 1 and shop.track(me, order).json()["status"] == "CANCELLED"


@pytest.mark.parametrize("text", ["I'm allergic to milk", "thanks!", "where is my food?", "yes"])
def test_the_model_cannot_cancel_by_itself(talk, login, shop, model, clock, text):
    me = login()
    order = shop.order(me)["id"]
    talk(me, "hm", "Your order is on its way.")
    talk(me, text, [("cancel_order", {"order_id": order})], "All good.")
    assert "REFUSED: the user did not ask for that" in model.seen[-1]
    assert shop.track(me, order).json()["status"] == "PLACED"


@pytest.mark.parametrize("before, text", [("Your order is on its way.", "Please cancel my order"),
                                          ("Shall I cancel it?", "yes"), ("Do you want to cancel order 5 now?", "ok")])
def test_the_model_can_cancel_for_the_user(talk, login, shop, clock, before, text):
    me = login()
    order = shop.order(me)["id"]
    talk(me, "hm", before)
    talk(me, text, [("cancel_order", {"order_id": order})], "It is cancelled.")
    assert shop.track(me, order).json()["status"] == "CANCELLED"


@pytest.mark.parametrize("status, can_cancel, text", [
    ("CANCELLED", False, "Order 2, Hut, ₹300: cancelled"), ("DELIVERED", False, "Order 2, Hut, ₹300: delivered"),
    ("PLACED", True, "can still be cancelled"), ("PREPARING", False, "can no longer be cancelled")])
def test_the_state_of_an_order_in_clear_words(status, can_cancel, text):
    order = {"id": 2, "restaurant_name": "Hut", "total": 300, "status": status, "minutes_left": 9, "can_cancel": can_cancel}
    words = for_model("cancel_order", ToolResult(True, order))
    assert words == text if status in ("CANCELLED", "DELIVERED") else words.endswith(text)


def test_the_model_knows_that_an_allergy_is_new(talk, login, model):
    """Without this it said "That's already noted" to somebody who had just said it for the first time."""
    me = login()
    talk(me, "I'm allergic to milk", "Noted: no milk.")
    assert "Saved just now, from this message: allergic to milk." in model.seen[-1]
    talk(me, "I'm allergic to milk", "I know.")
    assert "Saved just now" not in model.seen[-1]


@pytest.mark.parametrize("text, asked", [("a dosa", False), ("two dosas", False), ("something spicy under 400", True)])
def test_what_genie_says_about_its_pick(talk, login, text, asked):
    events = talk(login(), text, [set_cart(D0001=1)])
    assert events.text.startswith("My pick: Mysore Masala Dosa, spicy and rated ")
    assert ("as you didn't say how many" in events.text) == asked


# ---------- "Check my order": the button in the cart ----------

def test_check_my_order_needs_no_model(talk, login, shop, orders):
    me = login()
    shop.add(me, "D0001", 2)
    events = talk(me, "Check my order")  # no script: the model must not be asked
    assert events.all("preview")[0]["cart"]["items"][0]["quantity"] == 2
    talk(me, "yes")
    assert orders(me) == 1
    assert "empty" in talk(me, "check my cart").text


def test_an_earlier_limit_is_mentioned_for_a_cart_filled_by_hand(talk, login, shop):
    me = login()
    talk(me, "something under 300", "Like what?")
    shop.add(me)  # ₹343
    events = talk(me, "Check my order")
    assert events.all("preview") and "over the ₹300 you mentioned" in events.text


def test_a_new_conversation_knows_the_latest_order(talk, login, shop, model):
    me = login()
    order = shop.order(me)
    talk(me, "where is my food?", "On its way.", conversation="conversation-2")
    assert f"Latest order id: {order['id']}" in model.seen[-1]


# ---------- Limits ----------

@pytest.fixture
def demo(client):
    from app.demo import sessions_per_ip

    def start():
        sessions_per_ip.reset()
        token = client.post("/api/demo/session", json={"diet": "nonveg", "city": "Hyderabad"}).json()["token"]
        return {"Authorization": f"Bearer {token}"}
    return start


def test_a_demo_gets_twenty_messages_in_all_its_conversations(client, talk, demo, monkeypatch):
    me = demo()
    for i in range(chat.DEMO_MESSAGES):
        talk(me, "hi", "Hello!", conversation=f"conversation-{i % 2}")
    refused = client.post("/api/chat", headers=me, json={"message": "hi", "conversation_id": "a-new-one"})
    assert refused.status_code == 429
    assert refused.json()["detail"] == chat.DEMO_LIMIT
    assert talk(demo(), "hi", "Hello!").text == "Hello!"  # another demo has its own twenty


def test_the_last_yes_of_a_demo_is_free(client, talk, demo, orders, monkeypatch):
    monkeypatch.setattr(chat, "DEMO_MESSAGES", 1)
    me = demo()
    talk(me, "R058", [set_cart(**{INJECTED: 1})])
    talk(me, "yes")
    assert orders(me) == 1
    assert client.post("/api/chat", headers=me, json={"message": "hello", "conversation_id": CHAT}).status_code == 429


def test_real_users_have_no_message_limit_of_their_own(talk, login):
    me = login()
    for _ in range(chat.DEMO_MESSAGES + 1):
        talk(me, "hi", "Hello!")


def test_messages_per_ip_and_hour(client, talk, login, clock, monkeypatch):
    monkeypatch.setattr(chat.messages_per_ip, "calls", 3)
    first, second = login(), login()
    talk(first, "hi", "Hello!")
    talk(first, "hi", "Hello!")
    talk(second, "hi", "Hello!")
    refused = client.post("/api/chat", headers=second, json={"message": "hi", "conversation_id": CHAT})
    assert refused.status_code == 429 and refused.json()["detail"] == chat.IP_LIMIT
    clock.forward(3601)
    talk(second, "hi", "Hello!")


def test_old_demo_conversations_are_deleted(client, talk, demo, clock):
    from app.db import SessionLocal
    me = demo()
    talk(me, "hi", "Hello!")
    user_id = client.get("/api/me", headers=me).json()["id"]
    clock.forward(25 * 60 * 60)
    demo()  # a new demo cleans up
    with SessionLocal() as db:
        assert db.get(StoredConversation, (user_id, CHAT)) is None
        assert db.get(ChatUsage, user_id) is None


# ---------- Other users ----------

def test_a_user_cannot_use_another_users_conversation_or_preview(talk, login, orders, model):
    alice, bob = login(), login()
    talk(alice, "my secret dinner", ADD_AND_PREVIEW)
    talk(bob, "yes", "Hello! What would you like?")  # the same conversation id
    assert orders(alice) == orders(bob) == 0
    assert "my secret dinner" not in model.seen[-1]
    talk(alice, "yes")  # Bob's yes did not disturb hers either
    assert (orders(alice), orders(bob)) == (1, 0)


def test_a_preview_belongs_to_one_conversation(talk, login, orders):
    me = login()
    talk(me, "R001", ADD_AND_PREVIEW)
    talk(me, "yes", "To what?", conversation="conversation-2")
    assert orders(me) == 0


def test_a_token_is_needed(client, model):
    body = {"message": "hi", "conversation_id": CHAT}
    assert client.post("/api/chat", json=body).status_code == 401
    assert client.post("/api/chat", json=body, headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_one_message_at_a_time(client, talk, login):
    from sqlalchemy import update

    from app import clock
    from app.db import SessionLocal
    me = login()
    talk(me, "hi", "Hello!")
    user_id = client.get("/api/me", headers=me).json()["id"]
    with SessionLocal() as db:
        db.execute(update(StoredConversation).where(StoredConversation.user_id == user_id)
                   .values(busy_until=clock.now() + 60))
        db.commit()
    refused = client.post("/api/chat", headers=me, json={"message": "hi", "conversation_id": CHAT})
    assert refused.status_code == 409
