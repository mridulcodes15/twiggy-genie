"""D0001 takes 10 minutes to cook."""
import pytest


def test_status_follows_the_clock(login, shop, clock):
    me = login()
    order = shop.order(me)
    eta = order["eta_minutes"]
    start = clock.time

    def status_at(minutes):
        clock.time = start + int(minutes * 60)
        return shop.track(me, order["id"]).json()["status"]

    assert status_at(0) == "PLACED"
    assert status_at(0.9) == "PLACED"
    assert status_at(1) == "ACCEPTED"
    assert status_at(2) == "PREPARING"
    assert status_at(9.9) == "PREPARING"
    assert status_at(10) == "OUT_FOR_DELIVERY"
    assert status_at(eta - 0.1) == "OUT_FOR_DELIVERY"
    assert status_at(eta) == "DELIVERED"
    assert status_at(eta + 10_000) == "DELIVERED"


def test_minutes_left(login, shop, clock):
    me = login()
    order = shop.order(me)
    assert order["minutes_left"] == order["eta_minutes"]
    clock.forward(5 * 60)
    assert shop.track(me, order["id"]).json()["minutes_left"] == order["eta_minutes"] - 5
    clock.forward(24 * 60 * 60)
    assert shop.track(me, order["id"]).json()["minutes_left"] == 0


@pytest.mark.parametrize("seconds", [0, 119])  # PLACED, ACCEPTED
def test_cancel_early(login, shop, clock, seconds):
    me = login()
    order = shop.order(me)
    clock.forward(seconds)
    cancelled = shop.cancel(me, order["id"])
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "CANCELLED"
    clock.forward(24 * 60 * 60)
    assert shop.track(me, order["id"]).json()["status"] == "CANCELLED"  # time does not bring it back
    again = shop.cancel(me, order["id"])
    assert again.status_code == 409 and again.json()["detail"] == "This order is already cancelled"


@pytest.mark.parametrize("minutes", [2, 10, 500])  # PREPARING, OUT_FOR_DELIVERY, DELIVERED
def test_cancel_too_late(login, shop, clock, minutes):
    me = login()
    order = shop.order(me)
    clock.forward(minutes * 60)
    before = shop.track(me, order["id"]).json()
    assert before["can_cancel"] is False
    refused = shop.cancel(me, order["id"])
    assert refused.status_code == 409 and "can no longer be cancelled" in refused.json()["detail"]
    assert not any(word.isupper() and len(word) > 1 for word in refused.json()["detail"].split())  # no "PREPARING" for people
    assert shop.track(me, order["id"]).json()["status"] == before["status"]


def test_somebody_who_comes_back_sees_what_is_on_its_way(client, login, shop, clock):
    me, other = login(), login()
    def on_the_way(headers):
        orders = client.get("/api/orders", headers=headers).json()["orders"]
        return [order["id"] for order in orders if order["status"] not in ("DELIVERED", "CANCELLED")]

    assert on_the_way(me) == []
    first, second, cancelled = shop.order(me), shop.order(me), shop.order(me)
    shop.cancel(me, cancelled["id"])
    assert on_the_way(me)[::-1] == [first["id"], second["id"]] and on_the_way(other) == []
    clock.forward(24 * 60 * 60)
    assert on_the_way(me) == []
    assert client.get("/api/orders").status_code == 401


def test_orders_are_private(login, shop):
    me, other = login(), login()
    order = shop.order(me)
    assert shop.track(other, order["id"]).status_code == 404
    assert shop.cancel(other, order["id"]).status_code == 404
    assert shop.track(other, 999_999).json() == shop.track(other, order["id"]).json()  # no hint that it exists
    assert shop.track(me, order["id"]).json()["status"] == "PLACED"
