"""Load restaurants and dishes from data/ into the database.

Runs at app startup and does nothing if restaurants are already loaded.
To run it by hand:  python -m app.seed
"""
import json
from pathlib import Path

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import Base, SessionLocal, engine
from .models import AllergenTag, Dish, Restaurant, VegType

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


# Each row is checked before it is saved. The data is untrusted, so a wrong type or an
# unknown veg_type / allergen tag stops the load instead of slipping past the safety checks.
class RestaurantRow(BaseModel):
    id: str = Field(pattern=r"^R\d{3}$")
    name: str
    city: str
    cuisine: str
    description: str
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    rating: float = Field(ge=0, le=5)
    open_hours: str
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class DishRow(BaseModel):
    id: str = Field(pattern=r"^D\d{4}$")
    restaurant_id: str
    name: str
    veg_type: VegType
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[AllergenTag]
    price: int = Field(gt=0)
    prep_minutes: int = Field(gt=0)
    rating: float = Field(ge=0, le=5)


def _read_json(name: str) -> list[dict]:
    with open(DATA_DIR / name, encoding="utf-8") as f:
        return json.load(f)


def load_catalogue(db: Session) -> bool:
    """Load the catalogue if it is not there yet. Returns True if it loaded something."""
    if db.scalar(select(Restaurant.id).limit(1)) is not None:
        return False

    restaurants = [RestaurantRow(**row) for row in _read_json("restaurants.json")]
    dishes = [DishRow(**row) for row in _read_json("dishes.json")]

    restaurant_ids = {r.id for r in restaurants}
    for d in dishes:
        if d.restaurant_id not in restaurant_ids:
            raise ValueError(f"Dish {d.id} points at unknown restaurant {d.restaurant_id}")

    db.add_all(Restaurant(**r.model_dump()) for r in restaurants)
    db.add_all(Dish(**d.model_dump()) for d in dishes)
    db.commit()  # one transaction: either everything is loaded or nothing is
    return True


if __name__ == "__main__":
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        loaded = load_catalogue(session)
        count = session.query(Dish).count()
    print(("Loaded" if loaded else "Already loaded:"), count, "dishes")
