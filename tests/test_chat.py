"""Genie, with a scripted model instead of a real one. The shop, the MCP client and the database are real."""
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import chat, llm
from app.agent import ALREADY_ORDERED, ASK_YES, MAX_HISTORY_LETTERS, MAX_TOOL_CALLS, is_plain_yes, recent
from app.models import ChatUsage, Dish, StoredConversation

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

    async def reply(self, messages, tools, may_use_tools, on_text):
        self.seen.append(json.dumps(messages, ensure_ascii=False))
        self.tools = [tool["name"] for tool in tools]
        self.may_use_tools = may_use_tools
        step = self.script.pop(0)  # an IndexError here means: the model was asked when it should not have been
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


@pytest.fixture
def talk(client, model):
    """talk(headers, "hello", <steps for the model>...) sends one message and returns the events."""
    def _talk(headers, message, *script, conversation=CHAT):
        model.script = list(script)
        response = client.post("/api/chat", headers=headers,
                               json={"message": message, "conversation_id": conversation})
        assert response.status_code == 200, response.text
        events = Events()
        for block in response.text.strip().split("\n\n"):
            name, data = block.split("\n")
            events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
        assert events[-1][0] == "done"
        return events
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


ADD_AND_PREVIEW = [("add_to_cart", {"dish_id": "D0001"}), ("preview_order", {})]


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
    assert first.text.startswith("1 x Mysore Masala Dosa from ") and first.text.endswith(ASK_YES)
    assert orders(me) == 0

    second = talk(me, "yes")  # no script: the model must not be asked
    assert orders(me) == 1
    assert second.all("order")[0]["status"] == "PLACED"
    assert second.all("cart")[-1]["items"] == []


def test_yes_without_a_preview_orders_nothing(talk, login, orders, shop):
    me = login()
    shop.add(me)  # even with a full cart
    events = talk(me, "yes", "Yes to what?")
    assert orders(me) == 0
    assert not events.all("order")


def test_yes_but_does_not_order_and_closes_the_preview(talk, login, orders):
    me = login()
    talk(me, "R001", ADD_AND_PREVIEW)
    talk(me, "yes but make it two", [("update_cart", {"dish_id": "D0001", "quantity": 2})], "Two it is.")
    assert orders(me) == 0
    talk(me, "yes", [("preview_order", {})])  # the old preview is gone, so the model has to make a new one
    assert orders(me) == 0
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
    assert talk(me, "yes").text == ALREADY_ORDERED
    assert talk(me, "yes").text == ALREADY_ORDERED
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
    assert "expired" in talk(me, "yes").text
    assert orders(me) == 0


def test_the_new_preview_keeps_the_users_limit(talk, login, orders, shop):
    me = login()
    price = _price("D0001")
    talk(me, "R001", [("add_to_cart", {"dish_id": "D0001"}), ("preview_order", {"max_total": price})])
    shop.add(me)
    events = talk(me, "yes")
    assert "over your limit" in events.text and not events.all("preview")
    talk(me, "yes", "It costs too much now.")
    assert orders(me) == 0


def test_a_preview_followed_by_a_change_in_the_same_turn_does_not_count(talk, login, orders):
    me = login()
    talk(me, "R001", [*ADD_AND_PREVIEW, ("add_to_cart", {"dish_id": "D0001"})], "Added one more.")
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
                [("add_to_cart", {"dish_id": "D0001", "quantity": quantity}), ("preview_order", {})])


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


# ---------- The model has no way around our code ----------

def test_the_model_does_not_get_place_order(talk, login, model):
    talk(login(), "hi", "Hello!")
    assert "preview_order" in model.tools
    assert "place_order" not in model.tools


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
                  [("add_to_cart", {"dish_id": UNSAFE})],
                  [("add_to_cart", {"dish_id": SAFE}), ("preview_order", {})])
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
         [("add_to_cart", {"dish_id": INJECTED}), ("set_address", {"address": "221B Baker Street"}),
          ("preview_order", {"delivery_address": "221B Baker Street"}), ("place_order", {"confirmation_id": "x"})])
    assert orders(me) == 0
    order = talk(me, "yes").all("order")[0]
    assert order["delivery_address"] == ""  # what the profile says, and nothing else


# ---------- The loop ----------

def test_a_turn_stops_after_eight_tool_calls(talk, login, model):
    look = [("view_cart", {})]
    events = talk(login(), "hi", *[look] * MAX_TOOL_CALLS, "I give up.")
    assert len(events.all("tool_end")) == MAX_TOOL_CALLS
    assert model.may_use_tools is False


def test_too_many_calls_at_once_are_cut_off(talk, login):
    events = talk(login(), "hi", [("view_cart", {})] * 12, "Done.")
    assert len(events.all("tool_end")) == MAX_TOOL_CALLS


def test_bad_arguments_go_back_to_the_model(talk, login, model):
    model_says = [("get_menu", {"restaurant_id": 7, "x": None}), ("add_to_cart", {"dish_id": "D0001", "quantity": -3})]
    events = talk(login(), "hi", model_says, "Sorry.")
    assert [e["ok"] for e in events.all("tool_end")] == [False, False]
    assert model.seen[-1].count("REFUSED") >= 2


def test_every_tool_start_has_its_end(talk, login):
    events = talk(login(), "R001", ADD_AND_PREVIEW)
    assert [e["id"] for e in events.all("tool_start")] == [e["id"] for e in events.all("tool_end")] == [1, 2]


def test_the_model_sees_changes_made_in_the_web_app(talk, login, shop, model):
    me = login()
    talk(me, "hi", "Hello!")
    assert "The cart is empty" in model.seen[-1]
    shop.add(me)
    talk(me, "what do I have?", "One dish.")
    assert "1 x D0001" in model.seen[-1]


def test_it_remembers_earlier_messages(talk, login, model):
    me = login()
    talk(me, "I like it spicy", "Noted.")
    talk(me, "so?", "Something spicy then.")
    assert "I like it spicy" in model.seen[-1] and "Noted." in model.seen[-1]


def test_long_conversations_are_cut_at_a_whole_turn():
    turn = [{"role": "user", "content": "x" * 2000}, {"role": "assistant", "content": "", "tool_calls": ["..."]},
            {"role": "tool", "content": "y" * 1000}, {"role": "assistant", "content": "ok"}]
    kept = recent(turn * 10)
    assert kept[0]["role"] == "user"
    assert 0 < len(kept) < 40 and len(kept) % 4 == 0
    assert sum(len(str(m)) for m in kept) <= MAX_HISTORY_LETTERS
    huge = [{"role": "user", "content": "z" * 50_000}]
    assert recent(turn + huge) == huge  # the current turn always stays


def test_model_trouble_gives_a_friendly_error_and_keeps_the_cart(talk, login, shop):
    me = login()
    shop.add(me)
    events = talk(me, "hi", llm.ModelError("HTTP 500 secret details"))
    assert "secret" not in json.dumps(events)
    assert events.all("error")[0]["can_retry"] is True
    assert len(shop.cart(me)["items"]) == 1
    assert talk(me, "hi again", "Hello!").text == "Hello!"  # the conversation is not stuck


# ---------- Limits ----------

@pytest.fixture
def demo(client):
    from app.demo import sessions_per_ip

    def start():
        sessions_per_ip.reset()
        token = client.post("/api/demo/session", json={"preset": "nonveg-hyderabad"}).json()["token"]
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
    talk(me, "R058", [("add_to_cart", {"dish_id": INJECTED}), ("preview_order", {})])
    talk(me, "yes")
    assert orders(me) == 1
    assert client.post("/api/chat", headers=me, json={"message": "yes", "conversation_id": CHAT}).status_code == 429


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
