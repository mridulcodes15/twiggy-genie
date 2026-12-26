"""Writes data/sides.json: Roti, Plain Rice and Jeera Rice for every restaurant that does not have them.

    python scripts/make_sides.py

The dataset has no plain bread or rice, so we chose the prices and times below ourselves. The file is in the repository. Run
this only after changing something here. The ids follow the order of the restaurants, so running it again gives the same file.
"""
import json
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"

# Price by the restaurant's price_band, 1 to 4. For comparison: the middle price of the dataset's dishes is ₹218 in band 1,
# ₹286 in band 2 and ₹341 in band 3. No restaurant is in band 4.
SIDES = [
    {"name": "Roti", "allergens": ["gluten"], "prep_minutes": 8, "prices": {1: 20, 2: 25, 3: 30, 4: 40}},  # without butter
    {"name": "Plain Rice", "allergens": [], "prep_minutes": 5, "prices": {1: 60, 2: 80, 3: 100, 4: 130}},
    {"name": "Jeera Rice", "allergens": [], "prep_minutes": 8, "prices": {1: 90, 2: 110, 3: 140, 4: 180}},  # tags as in the dataset
]


def make_sides(restaurants: list[dict], dishes: list[dict]) -> list[dict]:
    on_the_menu = {(dish["restaurant_id"], dish["name"].split(" (")[0]) for dish in dishes}  # "Jeera Rice (Large)" counts too
    rows = []
    for place in restaurants:
        for side in SIDES:
            if (place["id"], side["name"]) not in on_the_menu:
                rows.append({
                    "id": f"S{len(rows) + 1:04}", "restaurant_id": place["id"], "name": side["name"],
                    "veg_type": "veg", "jain_friendly": True, "spice_level": 0, "allergens": side["allergens"],
                    "price": side["prices"][place["price_band"]], "prep_minutes": side["prep_minutes"],
                    "rating": place["rating"],  # nobody has rated the side, so it has the rating of its restaurant
                })
    return rows


def read(name: str) -> list[dict]:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    rows = make_sides(read("restaurants.json"), read("dishes.json"))
    lines = ",\n".join(json.dumps(row) for row in rows)  # one side per line, so that a change is easy to see
    (DATA / "sides.json").write_text(f"[\n{lines}\n]\n", encoding="utf-8", newline="\n")
    print(f"sides: {len(rows)}")
