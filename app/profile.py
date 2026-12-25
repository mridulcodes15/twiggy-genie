"""What the user eats and where they are. Two separate things: changing one never touches the other.

These routes are for the user's own taps in the web app. They can also make the food rules looser. No AI assistant
gets here: the MCP tools and Genie only have add_restriction, which can only make them stricter.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .auth import current_user
from .cart import lock_user
from .db import get_db
from .eta import find_city, nearest_city
from .models import User
from .orders import unsafe_orders
from .restrictions import with_added
from .schemas import ChangedProfile, Location, NewUser, ProfileChange, ProfileResponse


def city_at(location: Location) -> str:
    city = nearest_city(location.latitude, location.longitude)
    if city is None:
        raise HTTPException(422, "We don't deliver there yet. Please pick one of our cities.")
    return city


def first_profile(body: NewUser) -> dict:
    """The profile of a new user, from the two questions at the start. The place is a city or a location, never a guess."""
    profile = body.model_dump(include={"diet", "allergens", "budget", "address", "city"})
    profile["allergens"] = with_added([], body.allergens)
    if body.location:
        profile |= {"city": city_at(body.location), **body.location.model_dump()}
    return profile


def change_profile(db: Session, user: User, change: ProfileChange) -> User:
    """Only what the request names. So a page that is a little behind cannot bring an old allergen list or city back."""
    lock_user(db, user)
    if change.diet:
        user.diet = change.diet
    if change.city and change.city != find_city(user.city):
        user.city = change.city
        user.address = ""  # a street in the old city would send the food to the wrong place
        user.latitude = user.longitude = None
    if change.address is not None:
        user.address = change.address
    if change.budget:
        user.budget = change.budget
    kept = [word for word in user.allergens if word not in change.remove_allergens]
    user.allergens = with_added(kept, change.add_allergens)
    db.commit()
    return user


router = APIRouter(prefix="/api/me", tags=["profile"])


@router.patch("", response_model=ChangedProfile)
def change_route(body: ProfileChange, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user = change_profile(db, user, body)
    return ProfileResponse.model_validate(user).model_dump() | {"unsafe_orders": unsafe_orders(db, user)}
