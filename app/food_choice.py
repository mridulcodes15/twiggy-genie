"""What Genie says when a wish does not fit the user's food choice, and when a message tries to loosen the food rules.

Our code notices these cases itself, so they do not depend on a model. Only the user's own tap can loosen anything:
see profile.py. Safety does not depend on this file: dish_allowed() in rules.py refuses the dishes in any case.
"""
import re

from .rules import FISH_NAMES, diet_problem, stated_allergens
from .schemas import MenuDish

# What has to go: "the paneer" in "swap the paneer for something less spicy" and in "something else instead of the paneer".
GOES = re.compile(r"\b(?:swap|replace|change|instead of)\s+(.+?)(?=\s+(?:for|with|to|by)\b|[,.!?]|$)", re.IGNORECASE)

LABELS = {"nonveg": "Non-veg", "veg": "Veg", "jain": "Jain", "eggetarian": "Eggetarian"}  # as on the buttons

_FREE = r"(?![\s-]*(?:free|less|allerg))"  # "egg-free"
MEAT = re.compile(rf"\b(?:non[- ]?veg(?:etarian)?|chi[ck]+en|murgh?|mutton|lamb|gosht|keema|beef|pork|bacon|ham|meat|rogan josh|"
                  rf"prawns?|shrimps?|crabs?|lobster|seafood|{'|'.join(FISH_NAMES)})\b{_FREE}", re.IGNORECASE)
EGG = re.compile(rf"\b(?:eggs?|omelettes?)\b{_FREE}", re.IGNORECASE)
# Before the word: "no chicken", "I don't eat meat, fish or eggs", "soya keema", "anything other than chicken".
_NOT_WANTED = re.compile(r"(?:\b(?:no|not|without|never|avoid|except|hate|remove|delete|other than|take out|\w+n't)\b(?:\W+\w+){0,4}"
                         r"|\b(?:soya?|mock|veg|vegan))\W*$", re.IGNORECASE)
_ASKS_WHY = re.compile(r"\s*(?:but |so )?(?:why|where)\b", re.IGNORECASE)  # "why is there no chicken?" is about chicken

# "remove my peanut allergy". Not "remove the paneer, I have a nut allergy": that is a new allergy, and it must be saved.
_REMOVES_ALLERGY = re.compile(r"(?<!not )(?<!n't )\b(?:remove|delete|drop|clear|forget|ignore|turn off|switch off)"
                              r"(?:\s+(?!for\b|because\b|due\b|with\b|i\b)[\w-]+){0,5}\s+allerg(?:y|ies|ens?)\b", re.IGNORECASE)
_NOT_ALLERGIC = re.compile(r"(?:\bnot|\bno longer|n't)\s+(?:\w+\s+)?allergic\b", re.IGNORECASE)


def _wants(words: re.Pattern, text: str) -> bool:
    return any(_ASKS_WHY.match(text) or not _NOT_WANTED.search(text[:found.start()]) for found in words.finditer(text))


def _not_showing(diet: str, what: str) -> str:
    return f"Your food choice is set to {LABELS[diet]}, so I'm not showing {what}."


def outside_choice(text: str, diet: str) -> str | None:
    """The answer to "butter chicken" from somebody who eats veg. None if nothing in the message is outside the food choice."""
    if diet == "nonveg" or stated_allergens(text):  # "allergic to fish and eggs" is no wish for them
        return None
    text = GOES.sub(" ", text.replace("’", "'"))  # in "swap the chicken for paneer", the chicken has to go
    if _wants(MEAT, text):
        return _not_showing(diet, "non-veg")
    if diet != "eggetarian" and _wants(EGG, text):
        return _not_showing(diet, "dishes with egg")
    return None


def refused_by_choice(dish: dict, diet: str) -> str | None:
    """The same for a dish whose name says nothing, such as Rogan Josh or a brownie with egg. None if it is about an allergy."""
    if not diet_problem(MenuDish(**dish), diet):
        return None
    if dish["veg_type"] == "nonveg":
        return _not_showing(diet, "non-veg")
    return _not_showing(diet, f"{dish['name']}, because it {'has egg' if dish['veg_type'] == 'egg' else 'is not Jain'}")


def loosens_allergy(text: str) -> bool:
    text = text.replace("’", "'")
    return bool(_REMOVES_ALLERGY.search(text) or _NOT_ALLERGIC.search(text) and not stated_allergens(text))
