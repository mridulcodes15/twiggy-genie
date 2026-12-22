"""Pretends that a restaurant and a rider are working on the order.

Nothing runs in the background. The status is worked out from the time that has passed, every
time somebody asks, so a server restart loses nothing and two servers always agree.
"""
import os

from .models import Order
from .schemas import OrderStatus

ACCEPTED_AFTER_MINUTES = 1
PREPARING_AFTER_MINUTES = 2

# For demos: SIMULATOR_SPEED=60 makes one real second count as one minute.
SPEED = float(os.getenv("SIMULATOR_SPEED", "1"))

CAN_CANCEL = ("PLACED", "ACCEPTED")  # once cooking starts it is too late


def minutes_passed(order: Order, now: int) -> float:
    return (now - order.placed_at) * SPEED / 60


def order_status(order: Order, now: int) -> OrderStatus:
    if order.status == "CANCELLED":  # the one change that comes from the user, not from time
        return "CANCELLED"
    minutes = minutes_passed(order, now)
    if minutes >= order.eta_minutes:
        return "DELIVERED"
    if minutes >= order.prep_minutes:  # cooked, so the rider leaves
        return "OUT_FOR_DELIVERY"
    if minutes >= PREPARING_AFTER_MINUTES:
        return "PREPARING"
    if minutes >= ACCEPTED_AFTER_MINUTES:
        return "ACCEPTED"
    return "PLACED"
