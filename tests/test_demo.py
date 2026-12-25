"""Demo sessions: the two questions, the 24 hours, the cleanup and the limit."""
import pytest
from sqlalchemy import func, select

from app.db import SessionLocal
from app.demo import sessions_per_ip
from app.limits import RateLimit
from app.models import ApiToken, CartItem, Confirmation, Order, OrderItem, User

DAY = 24 * 60 * 60


@pytest.fixture(autouse=True)
def fresh_limit():
    sessions_per_ip.reset()


VEG_MUMBAI = {"diet": "veg", "city": "Mumbai"}


def start(client, answers=VEG_MUMBAI, **headers):
    return client.post("/api/demo/session", json=answers, headers=headers)


def demo_user(client, answers=VEG_MUMBAI):
    return {"Authorization": f"Bearer {start(client, answers).json()['token']}"}


def test_the_answers_become_the_profile(client):
    me = client.get("/api/me", headers=demo_user(client, {"diet": "jain", "allergens": ["peanut"], "city": "Chennai"})).json()
    assert (me["diet"], me["allergens"], me["city"], me["is_demo"]) == ("jain", ["peanut"], "Chennai", True)


def test_the_location_picks_the_city_and_nothing_else(client):
    location = {"latitude": 28.6139123, "longitude": 77.2090456}
    me = client.get("/api/me", headers=demo_user(client, {"diet": "nonveg", "location": location})).json()
    assert (me["city"], me["latitude"], me["longitude"], me["diet"]) == ("Delhi", 28.614, 77.209, "nonveg")


@pytest.mark.parametrize("answers", [
    {}, {"preset": "veg-mumbai"}, {"diet": "veg"}, {"city": "Pune"},  # nothing is guessed
    {"diet": "vegan", "city": "Pune"}, {"diet": "veg", "city": "Jaipur"}, {"diet": "veg", "city": ""},
    {"diet": "veg", "city": "Pune", "location": {"latitude": 18.5, "longitude": 73.8}},  # which one?
    {"diet": "veg", "location": {"latitude": 18.5}}])
def test_missing_or_wrong_answers_are_refused(client, answers):
    assert start(client, answers).status_code == 422


def test_a_place_outside_our_cities_does_not_use_up_a_demo(client):
    for _ in range(25):
        refused = start(client, {"diet": "veg", "location": {"latitude": 26.91, "longitude": 75.79}})  # Jaipur
        assert refused.status_code == 422 and "Please pick one of our cities" in refused.json()["detail"]
    assert start(client).status_code == 201


def test_each_session_is_a_new_user(client):
    ids = {client.get("/api/me", headers=demo_user(client)).json()["id"] for _ in range(2)}
    assert len(ids) == 2


def test_other_users_are_not_demo_users(client, login):
    assert client.get("/api/me", headers=login()).json()["is_demo"] is False


def test_token_expires_after_24_hours(client, clock):
    me = demo_user(client)
    clock.forward(DAY - 1)
    assert client.get("/api/me", headers=me).status_code == 200
    clock.forward(1)
    assert client.get("/api/me", headers=me).status_code == 401


def test_a_demo_user_can_order_like_anybody_else(client, shop):
    me = demo_user(client)
    menu = client.get("/api/restaurants", headers=me).json()["restaurants"][0]
    dishes = client.get(f"/api/restaurants/{menu['id']}/menu", headers=me).json()["dishes"]
    order = shop.order(me, next(d["id"] for d in dishes if d["allowed"]))
    assert order["status"] == "PLACED" and order["delivery_city"] == "Mumbai"


def rows(user_id):
    """How many rows this user has in each table."""
    with SessionLocal() as db:
        count = {t.__tablename__: db.scalar(select(func.count()).select_from(t).where(t.user_id == user_id))
                 for t in (Order, CartItem, Confirmation, ApiToken)}
        count["users"] = db.scalar(select(func.count()).select_from(User).where(User.id == user_id))
        count["order_items"] = db.scalar(select(func.count()).select_from(OrderItem).join(Order)
                                         .where(Order.user_id == user_id))
        return count


def test_cleanup_deletes_old_demo_users_and_only_them(client, login, shop, clock):
    """An old demo user, a newer one, a test user and a signed-up user, each with an order and a full cart."""
    def fill(headers):
        client.put("/api/me", headers=headers, json={"diet": "nonveg", "city": "Bengaluru"})
        shop.order(headers)
        shop.add(headers)
        return client.get("/api/me", headers=headers).json()["id"]

    signup = client.post("/api/signup", json={"email": f"demo{clock.time}@example.com", "password": "test-password-1",
                                              "diet": "nonveg", "city": "Bengaluru"})
    keep = [fill(login()), fill({"Authorization": f"Bearer {signup.json()['token']}"})]
    old = fill(demo_user(client))
    clock.forward(60)
    newer = fill(demo_user(client))
    before = {user: rows(user) for user in [*keep, newer]}
    assert all(rows(old).values())  # there is something to delete in every table

    clock.forward(DAY - 60)  # the old one is now exactly 24 hours old: not yet
    start(client)
    assert rows(old)["users"] == 1

    clock.forward(1)
    start(client)
    assert not any(rows(old).values())
    assert {user: rows(user) for user in [*keep, newer]} == before


def test_a_user_without_the_demo_mark_survives_any_age(client, login, clock):
    user_id = client.get("/api/me", headers=login()).json()["id"]
    clock.forward(1000 * DAY)
    start(client)
    assert rows(user_id)["users"] == 1


def test_limit_per_ip(client, clock):
    def from_ip(ip):
        return start(client, **{"X-Forwarded-For": ip}).status_code

    assert [from_ip("1.1.1.1") for _ in range(20)] == [201] * 20
    assert from_ip("1.1.1.1") == 429
    assert from_ip("2.2.2.2") == 201  # somebody else is not affected
    assert from_ip("9.9.9.9, 1.1.1.1") == 429  # a made-up address at the front does not help
    clock.forward(60 * 60)
    assert from_ip("1.1.1.1") == 201


def test_limit_message_is_friendly(client):
    for _ in range(20):
        start(client)
    refused = start(client)
    assert refused.status_code == 429 and "create a free account" in refused.json()["detail"]
    assert refused.headers["retry-after"] == "3600"


def test_eval_tokens_are_not_limited_like_demos_and_last_90_days(client, login, clock):
    tokens = [login() for _ in range(25)]
    clock.forward(90 * DAY - 1)
    assert client.get("/api/me", headers=tokens[0]).status_code == 200


def test_rate_limit_forgets_old_callers(clock):
    limit = RateLimit(calls=1, seconds=60)
    assert limit.allow("a") and not limit.allow("a")
    clock.forward(60)
    assert limit.allow("b")
    assert list(limit._times) == ["b"]  # "a" is gone, so memory does not grow
