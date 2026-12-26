"""The searches of the before/after test for the sides: see test_sides.py.

search_answers.json holds a fingerprint of every answer, recorded on 27 December 2026 with the code from before the sides:

    python -m tests.search_cases      was run once, then. Running it again would record today's answers as the "before".
"""
import hashlib
import json
from pathlib import Path

from sqlalchemy.orm import Session

from app.agent_tools import ToolResult, for_model
from app.catalogue import get_menu, search_restaurants
from app.models import User
from app.schemas import MenuFilters, SearchFilters
from app.suggestions import suggestions

RECORDED = Path(__file__).parent / "search_answers.json"

# Every city, every diet, and allergies that the sides have (gluten) and do not have.
USERS = {
    "Bengaluru, everything": User(diet="nonveg", allergens=[], city="Bengaluru", budget=500),
    "Bengaluru, jain, no gluten": User(diet="jain", allergens=["gluten"], city="Bengaluru", budget=300),
    "Mumbai, veg": User(diet="veg", allergens=[], city="Mumbai", budget=0),
    "Mumbai, jain": User(diet="jain", allergens=[], city="Mumbai", budget=500),
    "Delhi, everything, no dairy": User(diet="nonveg", allergens=["dairy"], city="Delhi", budget=500),
    "Delhi, veg, no nuts": User(diet="veg", allergens=["nuts"], city="Delhi", budget=500),
    "Hyderabad, eggetarian": User(diet="eggetarian", allergens=[], city="Hyderabad", budget=500),
    "Hyderabad, jain, no soy": User(diet="jain", allergens=["soy"], city="Hyderabad", budget=500),
    "Chennai, everything, no shellfish": User(diet="nonveg", allergens=["shellfish"], city="Chennai", budget=500),
    "Chennai, veg, no gluten and dairy": User(diet="veg", allergens=["gluten", "dairy"], city="Chennai", budget=500),
    "Pune, jain, no dairy": User(diet="jain", allergens=["dairy"], city="Pune", budget=500),
    "Pune, everything, a location": User(diet="nonveg", allergens=[], city="Pune", budget=500, latitude=18.52, longitude=73.856),
    "Pune, sesame": User(diet="veg", allergens=["sesame"], city="Pune", budget=500),
    "Atlantis": User(diet="veg", allergens=[], city="Atlantis", budget=500),
}

SEARCHES = [
    {}, {"veg": True},
    *({"max_price": price} for price in (20, 50, 100, 150, 200, 300, 400)),
    *({"max_eta_minutes": minutes} for minutes in (15, 20, 25, 30, 45, 60)),
    *({"spice_min": level} for level in (0, 2, 4, 5)), *({"spice_max": level} for level in (0, 1, 3)),
    {"spice_max": 0, "max_price": 100, "max_eta_minutes": 30}, {"min_rating": 4.5}, {"min_rating": 4, "veg": True, "max_price": 150},
    *({"cuisine": name} for name in ("South Indian", "North Indian", "Chinese", "Biryani", "Street Food", "Healthy", "Desserts",
                                     "Seafood", "Thai")),
    {"cuisine": "North Indian", "max_price": 100}, {"cuisine": "Desserts", "spice_max": 0, "max_eta_minutes": 30},
    *({"dish": name} for name in ("biryani", "chicken biryani", "paneer", "dosa", "dal", "dal makhani", "thali", "egg fried rice",
                                  "fried rice", "lemon rice", "jeera", "plain", "plain dosa", "white rice", "rice bowl", "paratha",
                                  "naan", "tandoori roti", "chiken biriyani", "limon rice", "panner tikka", "sushi", "prawn curry")),
    {"dish": "paneer", "max_price": 100}, {"dish": "lemon rice", "spice_max": 1, "max_eta_minutes": 45},
    *({"restaurant_id": place} for place in ("R001", "R010", "R024", "R058", "R077", "R093", "R999")),
    {"restaurant_id": "R001", "max_price": 60}, {"restaurant_id": "R010", "dish": "dosa"},
    {"restaurant": "spice house"}, {"restaurant": "nowhere"},
]
MENUS = [("R001", {"spice_max": 1}), ("R010", {"spice_min": 0}), ("R024", {"spice_min": 2, "spice_max": 3})]


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:10]


def answers(db: Session, user: User) -> dict[str, str]:
    """For each search: what MCP and the web page get, and what the model in Genie reads. Both in one fingerprint."""
    found = {}
    for filters in SEARCHES:
        answer = search_restaurants(db, user, SearchFilters(**filters)).model_dump(mode="json")
        text = for_model("search_restaurants", ToolResult(True, answer))
        found[json.dumps(filters)] = fingerprint(json.dumps(answer) + text)
    for place, filters in MENUS:
        menu = get_menu(db, user, place, MenuFilters(**filters)).model_dump(mode="json")
        found[f"menu {place} {json.dumps(filters)}"] = fingerprint(json.dumps(menu) + for_model("get_menu", ToolResult(True, menu)))
    found["suggestions"] = fingerprint(json.dumps([tip.model_dump() for tip in suggestions(db, user)]))
    return found


if __name__ == "__main__":
    from sqlalchemy import create_engine

    from app.models import Base
    from app.seed import load_catalogue
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        load_catalogue(session)
        RECORDED.write_text(json.dumps({name: answers(session, user) for name, user in USERS.items()}, indent=1) + "\n", encoding="utf-8")
