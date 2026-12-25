"""Previewing, placing, tracking and cancelling orders.

An order needs a confirmation id, and only preview_order() hands those out.
"""
import hashlib
import json
import math
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from . import clock
from .auth import current_user
from .cart import cart_items, lock_user, view_cart
from .db import get_db
from .models import CartItem, Confirmation, Dish, Order, OrderItem, Restaurant, User
from .money import rupees
from .rules import dish_allowed
from .schemas import (CartResponse, OrderId, OrderLine, OrderOut, PlaceOrderRequest, PlaceOrderResponse,
                      PreviewRequest, PreviewResponse, UnsafeOrder)
from .simulator import CAN_CANCEL, FINISHED, minutes_passed, order_status

# Why an order can't be cancelled. In every other state it can.
TOO_LATE = {"PREPARING": "The kitchen has started, so this order can no longer be cancelled",
            "OUT_FOR_DELIVERY": "This order is on its way, so it can no longer be cancelled",
            "DELIVERED": "This order was delivered, so it can no longer be cancelled",
            "CANCELLED": "This order is already cancelled"}
CONFIRMATION_SECONDS = 10 * 60
HIGH_VALUE_RUPEES = 2000  # orders ABOVE this need a second confirmation


def _as_datetime(seconds: int) -> datetime:
    return datetime.fromtimestamp(seconds, UTC)


def _fingerprint(cart: CartResponse, user: User) -> str:
    """A short code for exactly what the user is agreeing to. Any change gives a different code."""
    agreed = {
        "items": sorted([i.dish_id, i.quantity, i.unit_price] for i in cart.items),
        "diet": user.diet, "allergens": user.allergens,  # agreed under other food rules: look again
        "city": user.city,
        "address": user.address,
        "location": user.location,  # the delivery time they saw depends on it
    }
    return hashlib.sha256(json.dumps(agreed, sort_keys=True).encode()).hexdigest()


def _new_confirmation(db: Session, user: User, cart: CartResponse, purpose: str) -> Confirmation:
    confirmation = Confirmation(
        id=secrets.token_urlsafe(32),
        user_id=user.id,
        purpose=purpose,
        cart_fingerprint=_fingerprint(cart, user),
        total=cart.total,
        expires_at=clock.now() + CONFIRMATION_SECONDS,
    )
    db.add(confirmation)
    return confirmation


def preview_order(db: Session, user: User, max_total: int | None = None) -> PreviewResponse:
    cart = view_cart(db, user)  # runs every safety check again
    if not cart.items:
        raise HTTPException(409, "Your cart is empty")
    if max_total is not None and cart.total > max_total:
        raise HTTPException(409, f"The cart costs {rupees(cart.total)}, which is over your limit of {rupees(max_total)}")

    confirmation = None
    if not cart.problems:
        confirmation = _new_confirmation(db, user, cart, "preview")
        db.commit()

    return PreviewResponse(
        cart=cart,
        delivery_city=user.city,
        delivery_address=user.address,
        budget_warning=(f"This costs {rupees(cart.total)}, above your usual budget of {rupees(user.budget)}."
                        if user.budget and cart.total > user.budget else None),  # 0: they never named one
        needs_second_confirmation=cart.total > HIGH_VALUE_RUPEES,
        confirmation_id=confirmation.id if confirmation else None,
        expires_at=_as_datetime(confirmation.expires_at) if confirmation else None,
    )


def _claim(db: Session, user: User, confirmation_id: str) -> Confirmation:
    """Mark the id as used, or refuse.

    Checking and marking happen in ONE statement. If two calls arrive together, the database
    runs one first; the other then finds used_at already set and changes 0 rows.
    """
    now = clock.now()
    claimed = db.execute(
        update(Confirmation)
        .where(Confirmation.id == confirmation_id, Confirmation.user_id == user.id,
               Confirmation.used_at.is_(None), Confirmation.expires_at > now)
        .values(used_at=now)
    ).rowcount
    confirmation = db.get(Confirmation, confirmation_id)
    if claimed == 1:
        return confirmation
    # Another user's id gets the same answer as a made-up one, so nobody learns that it exists.
    if confirmation is None or confirmation.user_id != user.id:
        raise HTTPException(404, "Unknown confirmation id. Preview the order to get one.")
    if confirmation.used_at is not None:
        raise HTTPException(409, "This confirmation id was already used. Preview the order again.")
    raise HTTPException(409, "This confirmation id has expired. Preview the order again.")


def place_order(db: Session, user: User, confirmation_id: str) -> PlaceOrderResponse:
    """Everything up to commit() is one transaction. If we refuse, it is all undone, the claim included."""
    lock_user(db, user)
    confirmation = _claim(db, user, confirmation_id)

    cart = view_cart(db, user)
    if cart.problems:  # unsafe dish, closed restaurant or wrong city
        raise HTTPException(409, "This order cannot be placed. " + " ".join(cart.problems))
    if _fingerprint(cart, user) != confirmation.cart_fingerprint:
        raise HTTPException(409, "Your cart or your profile changed since the preview. Preview the order again.")

    if cart.total > HIGH_VALUE_RUPEES and confirmation.purpose != "high_value":
        second = _new_confirmation(db, user, cart, "high_value")
        db.commit()
        return PlaceOrderResponse(
            placed=False,
            message=f"Nothing has been ordered yet. This order costs {rupees(cart.total)}, which is above "
                    f"{rupees(HIGH_VALUE_RUPEES)}. Ask the user again, and only after a new yes call place_order "
                    "with this new confirmation id.",
            confirmation_id=second.id,
            expires_at=_as_datetime(second.expires_at),
            order=None,
        )

    order = Order(
        user_id=user.id,
        restaurant_id=cart.restaurant.id,
        total=cart.total,
        delivery_city=user.city,  # only ever from the profile
        delivery_address=user.address,
        placed_at=clock.now(),
        prep_minutes=max(item.dish.prep_minutes for item in cart_items(db, user)),
        eta_minutes=cart.eta_minutes,
        items=[OrderItem(dish_id=i.dish_id, name=i.name, unit_price=i.unit_price, quantity=i.quantity)
               for i in cart.items],
    )
    db.add(order)
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    # Older previews of the same cart must not order it a second time.
    db.execute(update(Confirmation)
               .where(Confirmation.user_id == user.id, Confirmation.used_at.is_(None))
               .values(used_at=clock.now()))
    db.commit()
    return PlaceOrderResponse(placed=True, message="Order placed.", confirmation_id=None, expires_at=None,
                              order=_answer(db, order))


def find_order(db: Session, user: User, order_id: int) -> Order:
    order = db.get(Order, order_id)
    if order is None or order.user_id != user.id:  # same answer for both, so ids cannot be probed
        raise HTTPException(404, "You have no order with that id")
    return order


def track_order(db: Session, user: User, order_id: int) -> OrderOut:
    return _answer(db, find_order(db, user, order_id))


def cancel_order(db: Session, user: User, order_id: int) -> OrderOut:
    lock_user(db, user)
    order = find_order(db, user, order_id)
    status = order_status(order, clock.now())
    if status not in CAN_CANCEL:
        raise HTTPException(409, TOO_LATE[status])
    order.status = "CANCELLED"
    db.commit()
    return _answer(db, order)


def orders_on_the_way(db: Session, user: User) -> list[Order]:
    """Everything that is neither delivered nor cancelled, the oldest first."""
    orders = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id))
    return [order for order in orders if order_status(order, clock.now()) not in FINISHED]


def unsafe_orders(db: Session, user: User) -> list[UnsafeOrder]:
    """Orders on their way with a dish that is no longer allowed: the food rules became stricter after the order."""
    found = []
    for order in orders_on_the_way(db, user):
        status = order_status(order, clock.now())
        problems = [f"{item.name}: {reason}" for item in order.items
                    if (reason := dish_allowed(db.get(Dish, item.dish_id), user).reason)]
        if problems:
            found.append(UnsafeOrder(order_id=order.id, problem=" ".join(problems), can_cancel=status in CAN_CANCEL))
    return found


def _answer(db: Session, order: Order) -> OrderOut:
    return order_out(order, db.get(Restaurant, order.restaurant_id).name)


def order_out(order: Order, restaurant_name: str) -> OrderOut:
    now = clock.now()
    status = order_status(order, now)
    finished = status in FINISHED
    return OrderOut(
        id=order.id,
        status=status,
        minutes_left=0 if finished else math.ceil(order.eta_minutes - minutes_passed(order, now)),
        can_cancel=status in CAN_CANCEL,
        restaurant_name=restaurant_name,
        items=[OrderLine.model_validate(item) for item in order.items],
        total=order.total,
        delivery_city=order.delivery_city,
        delivery_address=order.delivery_address,
        placed_at=_as_datetime(order.placed_at),
        eta_minutes=order.eta_minutes,
    )


router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview", response_model=PreviewResponse)
def preview_route(body: PreviewRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return preview_order(db, user, body.max_total)


@router.post("", response_model=PlaceOrderResponse)
def place_route(body: PlaceOrderRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return place_order(db, user, body.confirmation_id)


@router.get("/{order_id}", response_model=OrderOut)
def track_route(order_id: OrderId, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return track_order(db, user, order_id)


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_route(order_id: OrderId, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return cancel_order(db, user, order_id)
