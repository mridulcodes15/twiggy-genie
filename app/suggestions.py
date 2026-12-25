"""The things to tap in an empty chat. Only those that find something for this user."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .auth import current_user
from .catalogue import find_matches, worth
from .db import get_db
from .models import User
from .schemas import SearchFilters, Suggestion

SHOWN = 4
# What the chip says, and the search that Genie will make of it. The first four that find something are shown.
CANDIDATES = [
    ("Something spicy under ₹400", SearchFilters(spice_min=4, max_price=400)),
    ("Chicken biryani for two", SearchFilters(dish="chicken biryani")),
    ("Something mild for two", SearchFilters(spice_max=1)),
    ("Lemon rice, please", SearchFilters(dish="lemon rice")),
    ("Paneer for 10 at the office", SearchFilters(dish="paneer")),
    ("Something medium spicy", SearchFilters(spice_min=2, spice_max=3)),
    ("Something sweet", SearchFilters(cuisine="Desserts")),
]


def suggestions(db: Session, user: User) -> list[Suggestion]:
    found = []
    for text, filters in CANDIDATES:
        matches = [(dish, match) for match in find_matches(db, user, filters) for dish in match.dishes]
        if matches and len(found) < SHOWN:
            dish, match = max(matches, key=lambda pair: worth(pair[0].rating, pair[0].prep_minutes + pair[1].travel))
            found.append(Suggestion(text=text, dish=dish.name, cuisine=match.restaurant.cuisine))
    return found


router = APIRouter(prefix="/api/suggestions", tags=["restaurants"])


@router.get("", response_model=list[Suggestion])
def suggestions_route(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return suggestions(db, user)
