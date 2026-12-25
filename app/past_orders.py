"""The user's old orders, and ordering one of them again.

"Order again" never orders. It fills the cart at today's prices, and from there everything goes the usual way: preview,
yes, order. So every safety rule holds without a second copy of it here.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from .auth import current_user
from .cart import cart_items, lock_user, view_cart
from .db import get_db
from .eta import travel_minutes
from .models import CartItem, Dish, Order, Restaurant, User
from .money import rupees
from .orders import find_order, order_out
from .rules import dish_allowed
from .schemas import OrderAgainRequest, OrderAgainResponse, OrderId, OrderList

SHOWN = 30  # the latest ones. Enough for "my usual", and a list that people still read.


def list_orders(db: Session, user: User) -> OrderList:
    """The user's latest orders with their status, the newest first."""
    orders = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc()).limit(SHOWN)
                        .options(selectinload(Order.items))).all()
    ids = {order.restaurant_id for order in orders}
    names = {place.id: place.name for place in db.scalars(select(Restaurant).where(Restaurant.id.in_(ids)))}  # all in one query
    return OrderList(orders=[order_out(order, names[order.restaurant_id]) for order in orders])


def _what_is_left(db: Session, user: User, order: Order) -> tuple[dict[str, int], list[str]]:
    """What of this order the user can have today, as dish id -> quantity, and in words what is different."""
    wanted, changes = {}, []
    for item in order.items:
        dish = db.get(Dish, item.dish_id)
        if dish is None:
            changes.append(f"{item.name} is no longer on the menu.")
        elif not (verdict := dish_allowed(dish, user)):
            changes.append(f"{item.name} is left out: {verdict.reason.removeprefix('Not allowed: ')}")
        else:
            wanted[dish.id] = item.quantity
            if dish.price != item.unit_price:
                changes.append(f"{item.name} now costs {rupees(dish.price)}. It was {rupees(item.unit_price)}.")
    return wanted, changes


def order_again(db: Session, user: User, order_id: int, replace_cart: bool = False) -> OrderAgainResponse:
    """Puts an old order into the cart, or refuses and leaves the cart as it is."""
    lock_user(db, user)
    order = find_order(db, user, order_id)
    restaurant = db.get(Restaurant, order.restaurant_id)
    if not restaurant.is_open:
        raise HTTPException(409, f"{restaurant.name} is closed right now, so it can't take this order")
    if travel_minutes(restaurant, user.city, user.location) is None:
        raise HTTPException(409, f"{restaurant.name} is in {restaurant.city} and cannot deliver to {user.city}")

    wanted, changes = _what_is_left(db, user, order)
    if not wanted:
        raise HTTPException(409, "Nothing of this order can be ordered today. " + " ".join(changes))

    if order.delivery_address and user.address and order.delivery_address != user.address:
        changes.append("It goes to your address of today, not to the one from then.")

    in_cart = {item.dish_id: item.quantity for item in cart_items(db, user)}
    if in_cart and in_cart != wanted and not replace_cart:
        return OrderAgainResponse(added=False, changes=changes, cart=view_cart(db, user),
                                  message="Nothing has changed yet, because the cart is not empty. Ask the user. Only if they "
                                          "agree, call order_again once more with replace_cart true.")

    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    db.add_all(CartItem(user_id=user.id, dish_id=dish_id, quantity=quantity) for dish_id, quantity in wanted.items())
    db.commit()
    return OrderAgainResponse(added=True, changes=changes, cart=view_cart(db, user),
                              message="The cart holds this order at today's prices. Nothing is ordered yet: preview it and wait "
                                      "for the user's yes.")


router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.get("", response_model=OrderList)
def list_route(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """For the list "Your orders", and for somebody who comes back while food is on its way."""
    return list_orders(db, user)


@router.post("/{order_id}/again", response_model=OrderAgainResponse)
def again_route(order_id: OrderId, body: OrderAgainRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return order_again(db, user, order_id, body.replace_cart)
