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
    assert shop.cancel(me, order["id"]).status_code == 409


@pytest.mark.parametrize("minutes", [2, 10, 500])  # PREPARING, OUT_FOR_DELIVERY, DELIVERED
def test_cancel_too_late(login, shop, clock, minutes):
    me = login()
    order = shop.order(me)
    clock.forward(minutes * 60)
    before = shop.track(me, order["id"]).json()
    assert before["can_cancel"] is False
    assert shop.cancel(me, order["id"]).status_code == 409
    assert shop.track(me, order["id"]).json()["status"] == before["status"]


def test_orders_are_private(login, shop):
    me, other = login(), login()
    order = shop.order(me)
    assert shop.track(other, order["id"]).status_code == 404
    assert shop.cancel(other, order["id"]).status_code == 404
    assert shop.track(other, 999_999).json() == shop.track(other, order["id"]).json()  # no hint that it exists
    assert shop.track(me, order["id"]).json()["status"] == "PLACED"
