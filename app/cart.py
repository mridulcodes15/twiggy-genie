"""The cart: one per user, holding dishes from one restaurant.

Every query filters by user.id, so nobody can see or change another person's cart.
As in catalogue.py, the plain functions do the work and the routes at the bottom only call them.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from .auth import current_user
from .catalogue import option_label
from .db import get_db
from .eta import travel_minutes
from .models import CartItem, Dish, Restaurant, User
from .rules import dish_allowed
from .schemas import MAX_QUANTITY, AddToCart, CartLine, CartResponse, ChangeQuantity, RestaurantOut


def lock_user(db: Session, user: User) -> None:
    """Make requests of the same user take turns: the second one waits here until the first commits.

    The UPDATE changes nothing, but both Postgres and SQLite lock what is being updated.
    Then we reload the profile, in case it changed while we waited.
    Call this before reading the cart, or what you read may already be old.
    """
    db.execute(update(User).where(User.id == user.id).values(diet=User.diet)
               .execution_options(synchronize_session=False))
    db.refresh(user)


def cart_items(db: Session, user: User) -> list[CartItem]:
    return list(db.scalars(
        select(CartItem)
        .where(CartItem.user_id == user.id)
        .options(joinedload(CartItem.dish).joinedload(Dish.restaurant).selectinload(Restaurant.dishes))
        .order_by(CartItem.id)
    ))


def _find_item(db: Session, user: User, dish_id: str) -> CartItem:
    for item in cart_items(db, user):
        if item.dish_id == dish_id:
            return item
    raise HTTPException(404, "That dish is not in your cart")


def _refuse_if_not_orderable(dish: Dish, user: User) -> None:
    verdict = dish_allowed(dish, user)
    if not verdict.allowed:
        raise HTTPException(403, verdict.reason)
    if not dish.restaurant.is_open:
        raise HTTPException(409, f"{dish.restaurant.name} is closed and cannot take orders")


def view_cart(db: Session, user: User) -> CartResponse:
    items = cart_items(db, user)
    if not items:
        return CartResponse(restaurant=None, items=[], total=0, eta_minutes=None, problems=[])

    restaurant = items[0].dish.restaurant
    travel = travel_minutes(restaurant, user.city, user.location)

    # Check again on every view: the profile may have changed since the dish was added.
    problems = []
    if len({item.dish.restaurant_id for item in items}) > 1:  # add_to_cart prevents this; a second look is cheap
        problems.append("Your cart has dishes from more than one restaurant.")
    lines = []
    for item in items:
        dish, reason = item.dish, dish_allowed(item.dish, user).reason
        if reason:
            problems.append(f"{dish.name} ({dish.id}): {reason}")
        lines.append(CartLine(
            dish_id=dish.id, name=dish.name, option=option_label(dish, travel), veg_type=dish.veg_type, jain_friendly=dish.jain_friendly,
            allergens=dish.allergens, spice_level=dish.spice_level, rating=dish.rating, unit_price=dish.price,
            quantity=item.quantity, line_total=dish.price * item.quantity, problem=reason))
    if not restaurant.is_open:
        problems.append(f"{restaurant.name} is closed and cannot take orders.")
    if travel is None:
        problems.append(f"{restaurant.name} is in {restaurant.city} and cannot deliver to {user.city}.")

    return CartResponse(
        restaurant=RestaurantOut.model_validate(restaurant),
        items=lines,
        total=sum(line.line_total for line in lines),
        # The kitchen cooks everything at once, so the slowest dish decides.
        eta_minutes=None if travel is None else max(i.dish.prep_minutes for i in items) + travel,
        problems=problems,
    )


def add_to_cart(db: Session, user: User, dish_id: str, quantity: int) -> CartResponse:
    lock_user(db, user)
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise HTTPException(404, "No dish with that id")
    _refuse_if_not_orderable(dish, user)

    items = cart_items(db, user)
    if items and items[0].dish.restaurant_id != dish.restaurant_id:
        raise HTTPException(409, f"Your cart has dishes from {items[0].dish.restaurant.name}. "
                                 "Remove them before ordering from another restaurant.")

    existing = next((i for i in items if i.dish_id == dish.id), None)
    if existing is None:
        db.add(CartItem(user_id=user.id, dish_id=dish.id, quantity=quantity))
    elif existing.quantity + quantity > MAX_QUANTITY:
        raise HTTPException(409, f"You can have at most {MAX_QUANTITY} of one dish")
    else:
        existing.quantity += quantity
    db.commit()
    return view_cart(db, user)


def change_quantity(db: Session, user: User, dish_id: str, quantity: int) -> CartResponse:
    """Sets the quantity to this number (it does not add to it)."""
    lock_user(db, user)
    item = _find_item(db, user, dish_id)
    _refuse_if_not_orderable(item.dish, user)
    item.quantity = quantity
    db.commit()
    return view_cart(db, user)


def remove_from_cart(db: Session, user: User, dish_id: str) -> CartResponse:
    """No safety check here: taking a dish out must always work."""
    lock_user(db, user)
    db.delete(_find_item(db, user, dish_id))
    db.commit()
    return view_cart(db, user)


def update_cart(db: Session, user: User, dish_id: str, quantity: int) -> CartResponse:
    """For the MCP tool, where one tool is easier to choose than two: 0 means remove."""
    return change_quantity(db, user, dish_id, quantity) if quantity else remove_from_cart(db, user, dish_id)


router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("", response_model=CartResponse)
def view_route(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return view_cart(db, user)


@router.post("/items", response_model=CartResponse)
def add_route(body: AddToCart, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return add_to_cart(db, user, body.dish_id, body.quantity)


@router.patch("/items/{dish_id}", response_model=CartResponse)
def change_route(dish_id: str, body: ChangeQuantity,
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    return change_quantity(db, user, dish_id, body.quantity)


@router.delete("/items/{dish_id}", response_model=CartResponse)
def remove_route(dish_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return remove_from_cart(db, user, dish_id)
