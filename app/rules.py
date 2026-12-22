"""The safety rules: may this user eat this dish?

This is the only place that decides. Search, menus, the cart and (later) orders all call
dish_allowed(), so no route or AI model can skip it. When in doubt, the answer is no.
"""
import re
from typing import NamedTuple

from .models import Dish, User

# "fish" is our own word: the dataset has no fish tag, so fish is found by dish name instead.
FISH = "fish"

# What people type -> what we check. Words here have spaces, never "_" or "-" (see _clean).
ALLERGEN_WORDS: dict[str, set[str]] = {
    "dairy": {"dairy"}, "milk": {"dairy"}, "lactose": {"dairy"}, "cheese": {"dairy"},
    "paneer": {"dairy"}, "butter": {"dairy"}, "ghee": {"dairy"}, "curd": {"dairy"},
    "egg": {"egg"}, "eggs": {"egg"},
    "gluten": {"gluten"}, "wheat": {"gluten"}, "maida": {"gluten"},
    "peanut": {"peanut"}, "peanuts": {"peanut"}, "groundnut": {"peanut"}, "groundnuts": {"peanut"},
    "soy": {"soy"}, "soya": {"soy"}, "soybean": {"soy"}, "soybeans": {"soy"}, "tofu": {"soy"},
    "tree nut": {"tree_nut"}, "tree nuts": {"tree_nut"},
    "almond": {"tree_nut"}, "almonds": {"tree_nut"}, "cashew": {"tree_nut"}, "cashews": {"tree_nut"},
    "walnut": {"tree_nut"}, "walnuts": {"tree_nut"}, "pistachio": {"tree_nut"}, "pistachios": {"tree_nut"},
    "nut": {"tree_nut", "peanut"}, "nuts": {"tree_nut", "peanut"},  # unclear, so block both
    "shellfish": {"shellfish"}, "prawn": {"shellfish"}, "prawns": {"shellfish"},
    "shrimp": {"shellfish"}, "shrimps": {"shellfish"}, "crab": {"shellfish"}, "lobster": {"shellfish"},
    "fish": {FISH},
    "seafood": {FISH, "shellfish"},
}

FISH_NAMES = (
    "fish", "pomfret", "paplet", "surmai", "seer", "kingfish", "rohu", "katla", "catla", "hilsa", "ilish",
    "bangda", "mackerel", "sardine", "sardines", "mathi", "anchovy", "anchovies", "nethili", "tuna",
    "salmon", "basa", "tilapia", "bombil", "bombay duck", "karimeen", "meen", "machli", "machhi", "maach",
    "cod", "snapper", "barramundi", "trout", "shark", "sole", "ladyfish", "rawas", "vanjaram", "koduva",
)
# \b means "edge of a word", so "cod" does not match inside another word.
_FISH_PATTERN = re.compile(r"\b(" + "|".join(FISH_NAMES) + r")\b", re.IGNORECASE)


class Verdict(NamedTuple):
    allowed: bool
    reason: str | None = None  # filled in when allowed is False

    def __bool__(self) -> bool:
        # A tuple with items in it normally counts as True. Without this,
        # `if dish_allowed(...)` would let every unsafe dish through.
        return self.allowed


def _clean(word: str) -> str:
    """' Tree_Nuts ' -> 'tree nuts'"""
    return " ".join(word.lower().replace("_", " ").replace("-", " ").split())


def unknown_allergens(user: User) -> list[str]:
    """The user's allergens that we have no way to check, such as sesame."""
    return [word for word in user.allergens if _clean(word) not in ALLERGEN_WORDS]


def _diet_problem(dish: Dish, diet: str) -> str | None:
    if diet == "nonveg":
        return None
    if diet == "eggetarian":
        return None if dish.veg_type in ("veg", "egg") else "it is non-vegetarian and your diet is eggetarian"
    if diet == "veg":
        return None if dish.veg_type == "veg" else f"it is marked {dish.veg_type} and your diet is veg"
    if diet == "jain":
        ok = dish.veg_type == "veg" and dish.jain_friendly
        return None if ok else "it is not Jain-friendly"
    return f"your diet '{diet}' is not one we can check"


def _contains(dish: Dish, allergen: str) -> bool:
    if allergen == FISH:
        return dish.veg_type == "nonveg" and _FISH_PATTERN.search(dish.name) is not None
    return allergen in dish.allergens


def dish_allowed(dish: Dish, user: User) -> Verdict:
    problem = _diet_problem(dish, user.diet)
    if problem:
        return Verdict(False, f"Not allowed: {problem}.")

    unknown = unknown_allergens(user)
    if unknown:
        return Verdict(False, f"Not allowed: our data has no information about {', '.join(unknown)}, "
                              "so we cannot confirm any dish is safe for you.")

    for word in user.allergens:
        for allergen in sorted(ALLERGEN_WORDS[_clean(word)]):
            if _contains(dish, allergen):
                return Verdict(False, f"Not allowed: it contains {allergen.replace('_', ' ')} "
                                      f"and you are allergic to {word}.")
    return Verdict(True)
