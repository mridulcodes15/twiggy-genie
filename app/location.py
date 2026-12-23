"""The user's own location, if they want to share it. It only makes the delivery time more exact.

It never decides where an order goes: that is the address in the profile (see orders.py).
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .auth import current_user
from .db import get_db
from .eta import find_city, nearest_city
from .models import User
from .schemas import Location, ProfileResponse

router = APIRouter(prefix="/api/me/location", tags=["profile"])


@router.put("", response_model=ProfileResponse)
def set_location(body: Location, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Saves the location and picks the nearest city. Nothing is saved if we do not deliver there."""
    city = nearest_city(body.latitude, body.longitude)
    if city is None:
        raise HTTPException(409, "We don't deliver there yet. Please pick one of our cities.")
    if city != find_city(user.city):
        user.city = city
        user.address = ""  # a street in the old city would send the food to the wrong place
    user.latitude, user.longitude = body.latitude, body.longitude
    db.commit()
    return user


@router.delete("", response_model=ProfileResponse)
def remove_location(user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.latitude = user.longitude = None
    db.commit()
    return user
