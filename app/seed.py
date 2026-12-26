"""Load restaurants, dishes and sides from data/ into the database.

The app never does this by itself. Run it once for a new database, and again whenever you like:

    python -m app.seed                   your own computer (or whatever DATABASE_URL says)
    python scripts/seed_production.py    the live database
"""
import json
from pathlib import Path

from pydantic import BaseModel, Field
from sqlalchemy import func, inspect, select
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


class SideRow(DishRow):
    """Our own additions, with ids that can never be those of a dataset dish: see sides.py."""
    id: str = Field(pattern=r"^S\d{4}$")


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


def load_sides(db: Session) -> int:
    """Add the sides that are not there yet, and return how many that were. It changes and removes nothing."""
    there = set(db.scalars(select(Dish.id).where(Dish.id.startswith("S"))))
    missing = [row for row in (SideRow(**row) for row in _read_json("sides.json")) if row.id not in there]
    db.add_all(Dish(**row.model_dump()) for row in missing)
    db.commit()  # one transaction, as above
    return len(missing)


def prepare_database() -> dict[str, int]:
    """Create missing tables, load what is missing, and count everything. Safe to run twice."""
    Base.metadata.create_all(engine)
    # create_all() never changes a table that exists. An older one would fail later, in front of a user.
    for table in Base.metadata.sorted_tables:
        there = {column["name"] for column in inspect(engine).get_columns(table.name)}
        if missing := [column.name for column in table.columns if column.name not in there]:
            raise ValueError(f"The table {table.name} is from an older version and lacks: {', '.join(missing)}. "
                             "Use a new, empty database.")
    with SessionLocal() as db:
        load_catalogue(db)
        load_sides(db)
        count = lambda query: db.scalar(select(func.count()).select_from(query.subquery()))
        return {"restaurants": count(select(Restaurant.id)),
                "dishes": count(select(Dish.id).where(Dish.id.startswith("D"))),
                "sides": count(select(Dish.id).where(Dish.id.startswith("S")))}


if __name__ == "__main__":
    for name, count in prepare_database().items():
        print(f"{name}: {count}")
