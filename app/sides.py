"""Sides: Roti, Plain Rice and Jeera Rice. We added them, they are not in the dataset. They are in data/sides.json.

A side is an ordinary dish in the database, and its id starts with S instead of D. So the cart, the food rules, the preview
and the orders need nothing special. Only the search does: a roti must not win a search for "something mild and quick".
It shows a side only to somebody who asks for it by name.
"""

NAMES = ("Roti", "Plain Rice", "Jeera Rice")

# Other words for the same thing, without a final s: see word_set() in catalogue.py.
SAME_WORD = {"chapati": "roti", "chapatti": "roti", "chapathi": "roti", "chawal": "rice"}
ASKS_FOR_SIDES = ({"roti"}, {"rice"}, {"plain", "rice"}, {"jeera", "rice"})

# These have a gravy, so Genie mentions the sides next to them. Nobody wants a roti with a dosa or a biryani.
CURRIES = {"Butter Chicken", "Chettinad Chicken", "Crab Masala", "Dal Makhani", "Kadai Paneer", "Paneer Butter Masala",
           "Prawn Curry", "Rogan Josh"}


def is_side(dish_id: str) -> bool:
    return dish_id.startswith("S")


def asked_for(words: set[str]) -> set[str] | None:
    """{"jeera", "chawal"} -> {"jeera", "rice"}. None if the words are not exactly the name of a side: "lemon rice" is a dish."""
    words = {SAME_WORD.get(word, word) for word in words}
    return words if words in ASKS_FOR_SIDES else None
