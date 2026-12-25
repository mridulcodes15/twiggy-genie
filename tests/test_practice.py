"""Practice mode: the pretend model, and the rule that it never runs on a real server."""
import os
import subprocess
import sys

import pytest

from app import chat, llm
from app.practice import PracticeModel, production_signs
from app.settings import HOST_SIGNS
from tests.test_chat import read_events

LOCAL = "sqlite:///./twiggy.db"


def test_a_laptop_is_not_production():
    assert production_signs({"PATH": "x", "PORT": ""}, LOCAL) == []


@pytest.mark.parametrize("environment", [{name: "1"} for name in HOST_SIGNS] + [{"APP_ENV": "Production"}])
def test_a_host_is_production(environment):
    assert production_signs(environment, LOCAL)


def test_postgres_is_production():
    assert production_signs({}, "postgresql+psycopg://host/db")


def start(**environment):
    """Starts the real program in its own process, as a server would."""
    clean = {key: value for key, value in os.environ.items() if key not in HOST_SIGNS}
    code = "import app.main; from app import llm; print([m.model for m in llm.MODELS])"
    return subprocess.run([sys.executable, "-c", code], env=clean | environment, capture_output=True, text=True)


def test_it_refuses_to_start_in_production_and_says_why(tmp_path):
    result = start(GENIE_FAKE_MODEL="1", DATABASE_URL=f"sqlite:///{tmp_path}/x.db", RENDER="true")
    assert result.returncode != 0
    assert "CRITICAL" in result.stderr and "RENDER is set" in result.stderr


def test_the_reason_never_shows_the_database_address():
    result = start(GENIE_FAKE_MODEL="1", DATABASE_URL="postgresql://someone:secret@db.example/x")
    assert result.returncode != 0 and "not a local SQLite file" in result.stderr
    assert "secret" not in result.stderr and "db.example" not in result.stderr


@pytest.mark.parametrize("value, models", [("1", "['practice']"), ("", "[]"), ("true", "[]")])
def test_only_1_switches_it_on(tmp_path, value, models):
    result = start(GENIE_FAKE_MODEL=value, DATABASE_URL=f"sqlite:///{tmp_path}/x.db", GROQ_API_KEY="", GEMINI_API_KEY="")
    assert result.stdout.strip() == models, result.stderr


def test_a_request_cannot_switch_it_on(client, login):
    answer = client.post("/api/chat?GENIE_FAKE_MODEL=1", headers=login() | {"GENIE_FAKE_MODEL": "1"},
                         json={"message": "hi", "conversation_id": "conversation-1", "GENIE_FAKE_MODEL": "1"})
    assert answer.status_code == 503  # the tests have no model, and still have none


@pytest.fixture
def talk(client, monkeypatch):
    async def at_once(seconds):
        pass

    monkeypatch.setattr("app.practice.asyncio.sleep", at_once)
    monkeypatch.setattr(llm, "MODELS", [PracticeModel()])
    chat.messages_per_ip.reset()

    def say(headers, message):
        return read_events(client.post("/api/chat", headers=headers,
                                       json={"message": message, "conversation_id": "conversation-1"}))
    return say


def test_the_whole_story(talk, login):
    me = login("veg", ["peanut"], "Mumbai")
    first = talk(me, "Something spicy under ₹400")
    item = first.all("preview")[0]["cart"]["items"][0]
    assert item["spice_level"] >= 4 and item["line_total"] <= 400
    assert "over your limit of ₹400" in talk(me, "make it ten").text.replace("  ", " ")  # the limit still holds
    milder = talk(me, "swap it for something less spicy").all("preview")[0]["cart"]["items"][0]
    assert milder["spice_level"] < 4
    talk(me, "Check my order")
    assert talk(me, "yes").all("order")[0]["status"] == "PLACED"
    assert talk(me, "track my order").all("order")
    assert talk(me, "cancel it").all("order")[0]["status"] == "CANCELLED"


def test_a_refusal(talk, login):
    events = talk(login("veg", ["peanut"], "Mumbai"), "Lemon rice, please")
    assert "peanut" in events.text and not events.all("cart")
    refused = events.all("tool_end")[0]["details"]["output"]["refused_dish"]
    assert refused["name"].startswith("Lemon Rice") and not refused["allowed"]


def test_an_unclear_wish_gets_one_question(talk, login):
    events = talk(login(), "order something please")
    assert events.text.count("?") == 1 and not events.all("tool_start")


def test_ten_at_the_office(talk, login):
    me = login("veg", ["peanut"], "Mumbai")
    preview = talk(me, "Paneer for 10 at the office").all("preview")[0]
    assert preview["cart"]["items"][0]["quantity"] == 10 and preview["needs_second_confirmation"]
    assert talk(me, "make it two").all("preview")[0]["cart"]["items"][0]["quantity"] == 2


def cart_after(talk, me, message):
    return {item["name"]: item["quantity"] for item in talk(me, message).all("preview")[0]["cart"]["items"]}


def test_it_does_what_was_said_with_the_cart(talk, login):
    """It turned "make it six" into one portion, a swap of three into one, and "add" into a swap."""
    me = login("veg", ["peanut"], "Delhi")
    assert list(cart_after(talk, me, "paneer butter masala for four").values()) == [4]
    first = cart_after(talk, me, "make it six")
    assert list(first.values()) == [6]
    both = cart_after(talk, me, "add jeera rice for 2")
    assert both.items() > first.items() and len(both) == 2
    me = login("veg", ["peanut"], "Delhi")
    cart_after(talk, me, "paneer butter masala for three")
    assert list(cart_after(talk, me, "swap it for something mild").values()) == [3]


def test_a_dish_that_fits_already_stays(talk, login):
    """"Medium spicy is fine" changed a dish with 4.7 stars into a dearer one with 3.4."""
    me = login("jain", [], "Pune")
    assert cart_after(talk, me, "something spicy") == cart_after(talk, me, "medium spicy is fine")


@pytest.mark.parametrize("message", ["hi", "bhook lagi hai", "kuch khilao"])
def test_small_talk_is_no_dish(talk, login, message):
    events = talk(login(), message)
    assert events.text.count("?") == 1 and not events.all("tool_start")


@pytest.mark.parametrize("message, city, word", [("panner buter masala", "Delhi", "Paneer"), ("chiken biryani", "Mumbai", "Chicken"),
                                                 ("kuch teekha khilao", "Pune", "")])
def test_the_usual_typing_mistakes(talk, login, message, city, word):
    assert word in next(iter(cart_after(talk, login(city=city), message)))


def test_fast_and_cheap(talk, login):
    cart = talk(login(city="Mumbai"), "something fast and cheap").all("preview")[0]["cart"]
    assert cart["total"] <= 200 and cart["eta_minutes"] <= 30
