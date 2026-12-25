"""Making the food rules stricter, from a chat or by any AI assistant. Never looser.

Whoever talks to an assistant could be tricked, and so could the assistant. So the worst this can do is hide dishes.
Making the rules looser needs a person who taps in the web app: see profile.py.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .auth import current_user
from .cart import lock_user, view_cart
from .db import get_db
from .models import User
from .orders import unsafe_orders
from .rules import already_covered, checked_allergens, unknown_allergens
from .schemas import Diet, RestrictionRequest, RestrictionResponse

# From loose to strict. Each diet allows only dishes that the one before it allows too.
DIETS: list[Diet] = ["nonveg", "eggetarian", "veg", "jain"]


def with_added(allergens: list[str], words: list[str]) -> list[str]:
    """The list with these words added. "eggs" is saved as "egg", the name that the web page ticks. A word that we cannot
    check is kept as it is."""
    new = set()
    for word in words:
        if not already_covered(word, allergens):
            new |= checked_allergens([word]) or {word}
    return sorted({*allergens, *new})


def add_restriction(db: Session, user: User, wanted: RestrictionRequest) -> RestrictionResponse:
    lock_user(db, user)
    if wanted.diet:
        if DIETS.index(wanted.diet) < DIETS.index(user.diet):
            raise HTTPException(403, f"Not allowed: this can only make the food rules stricter, and {wanted.diet} is looser "
                                     f"than {user.diet}. The user can change it in their profile.")
        user.diet = wanted.diet
    user.allergens = with_added(user.allergens, wanted.allergens)
    db.commit()
    return RestrictionResponse(diet=user.diet, allergens=user.allergens, unknown_allergens=unknown_allergens(user),
                               cart_problems=view_cart(db, user).problems, unsafe_orders=unsafe_orders(db, user))


router = APIRouter(prefix="/api/me/restrictions", tags=["profile"])


@router.post("", response_model=RestrictionResponse)
def add_route(body: RestrictionRequest, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return add_restriction(db, user, body)
