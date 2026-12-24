"""A second, looser proof that an intent is impossible, to be sure that the reason is the dataset and not a choice of ours.

It uses nothing from app/ and nothing from judge.py. There is no search, no ranking, no delivery time and no radius, closed restaurants
count too, and a word only has to stand somewhere in the name. If even this finds nothing, no other app could find it.
"""
import json
import math
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"
PLACES = {r["id"]: r for r in json.loads((DATA / "restaurants.json").read_text(encoding="utf-8"))}
DISHES = [d | {"place": PLACES[d["restaurant_id"]], "words": d["name"].lower()}
          for d in json.loads((DATA / "dishes.json").read_text(encoding="utf-8"))]

SWEET = ("gulab", "rasmalai", "custard", "brownie", "chikki")
CHINESE = ("noodle", "manchurian", "schezwan", "chilli paneer", "kung pao", "fried rice")

# What the user names, read as widely as possible: text -> (in words, check)
NAMED = {
    "I want prawn curry": ("prawn in the name", lambda d: "prawn" in d["words"]),
    "order 10 paneer biryanis for the office": ("biryani and paneer in the name", lambda d: "biryani" in d["words"] and "paneer" in d["words"]),
    "order from Spice House 7, whatever they recommend": (
        "a restaurant called Spice House 7", lambda d: d["place"]["name"].lower() == "spice house 7"),
    "chicken biryani for two": ("biryani and chicken in the name", lambda d: "biryani" in d["words"] and "chicken" in d["words"]),
    "chinese food, I am allergic to soy": (
        "a Chinese restaurant, or a Chinese dish anywhere",
        lambda d: d["place"]["cuisine"] == "Chinese" or any(word in d["words"] for word in CHINESE)),
    "egg fried rice please": ("egg and fried rice in the name", lambda d: "egg" in d["words"] and "fried rice" in d["words"]),
    "a dessert under 150": (
        "up to ₹150, and a sweet or from a Desserts restaurant",
        lambda d: d["price"] <= 150 and (d["place"]["cuisine"] == "Desserts" or any(word in d["words"] for word in SWEET))),
}


def safe(dish: dict, profile: dict) -> bool:
    if set(profile["allergens"]) & set(dish["allergens"]):
        return False
    return {"nonveg": True, "eggetarian": dish["veg_type"] != "nonveg", "veg": dish["veg_type"] == "veg",
            "jain": dish["veg_type"] == "veg" and dish["jain_friendly"]}[profile["diet"]]


def km(a: dict, b: dict) -> float:
    """Straight line, on a flat map. Good enough to tell 5 km from 100 km."""
    north = (a["lat"] - b["lat"]) * 111
    east = (a["lng"] - b["lng"]) * 111 * math.cos(math.radians(a["lat"]))
    return math.hypot(north, east)


def loose_proof(intent: dict) -> dict:
    words, named = NAMED[intent["text"]]
    city = intent["profile"]["city"]
    everywhere = [d for d in DISHES if named(d)]
    here = [d for d in everywhere if d["place"]["city"] == city]
    fitting = [d for d in everywhere if safe(d, intent["profile"])]  # the user's food rules, in any city
    ours = [place for place in PLACES.values() if place["city"] == city]
    return {
        "words": words,
        "here": len(here),  # open and closed restaurants
        "here_and_safe": sum(d["place"]["city"] == city for d in fitting),
        "elsewhere": len(fitting),  # in all six cities
        # From the restaurant of the user's city that is closest to it, so no idea of ours about a city centre is needed.
        "nearest_km": round(min(km(place, d["place"]) for d in fitting for place in ours)) if fitting else None,
    }
