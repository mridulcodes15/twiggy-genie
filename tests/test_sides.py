"""Roti, Plain Rice and Jeera Rice: found by name and on the full menu, and nowhere else."""
import json
import sys
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.models import Base, Dish, Restaurant
from app.seed import DATA_DIR, load_catalogue, load_sides
from app.sides import CURRIES, NAMES, asked_for

sys.path.insert(0, str(Path(__file__).parent))  # so that search_cases is found
from search_cases import RECORDED, USERS, answers  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
from make_sides import make_sides  # noqa: E402

URL = "/api/restaurants"
SIDES, DISHES, PLACES = (json.loads((DATA_DIR / f"{name}.json").read_text(encoding="utf-8")) for name in ("sides", "dishes", "restaurants"))


def find(client, headers, dish, **filters):
    return client.get(URL, headers=headers, params={"dish": dish, **filters}).json()


def names(answer):
    return {dish["name"].split(" (")[0] for place in answer["restaurants"] for dish in place["dishes"]}


def side_of(place, name):
    return next(side for side in SIDES if side["restaurant_id"] == place and side["name"] == name)


# ---------- Before and after ----------

@pytest.fixture(scope="module")
def catalogue():
    """catalogue(with_sides) opens a database of its own, so that both can be compared."""
    engines = {}
    for with_sides in (False, True):
        engines[with_sides] = create_engine("sqlite://")
        Base.metadata.create_all(engines[with_sides])
        with Session(engines[with_sides]) as db:
            load_catalogue(db)
            if with_sides:
                assert load_sides(db) == len(SIDES)
    return lambda with_sides: Session(engines[with_sides])


@pytest.mark.parametrize("name", USERS)
@pytest.mark.parametrize("with_sides", [False, True], ids=["before the sides are loaded", "with the sides"])
def test_all_other_searches_answer_exactly_as_before(catalogue, name, with_sides):
    """Recorded with the code from before the sides: every field, the order, the reasons, and what Genie's model reads."""
    with catalogue(with_sides) as db:
        assert answers(db, USERS[name]) == json.loads(RECORDED.read_text(encoding="utf-8"))[name]


@pytest.mark.parametrize("name", ["Mumbai, jain", "Delhi, everything, no dairy", "Pune, everything, a location"])
def test_the_same_in_the_database_of_the_app(database, name):
    """With `pytest --postgres` this is Postgres, which sorts and searches in its own way."""
    from app.db import SessionLocal
    with SessionLocal() as db:
        assert answers(db, USERS[name]) == json.loads(RECORDED.read_text(encoding="utf-8"))[name]


# ---------- The file ----------

def test_every_restaurant_has_all_three_once():
    of_the_dataset = {(d["restaurant_id"], d["name"].split(" (")[0]) for d in DISHES}
    ours = [(s["restaurant_id"], s["name"]) for s in SIDES]
    assert len(set(ours)) == len(ours) and not of_the_dataset & set(ours)
    assert of_the_dataset | set(ours) >= {(place["id"], name) for place in PLACES for name in NAMES}
    assert [side["id"] for side in SIDES] == [f"S{n:04}" for n in range(1, len(SIDES) + 1)]
    assert Counter(side["name"] for side in SIDES) == {"Roti": 120, "Plain Rice": 120, "Jeera Rice": 105}


def test_the_file_is_what_the_script_writes():
    assert make_sides(PLACES, DISHES) == SIDES


def test_the_tags():
    in_the_dataset = {(d["veg_type"], d["jain_friendly"], tuple(d["allergens"])) for d in DISHES if d["name"].startswith("Jeera Rice")}
    tags = {side["name"]: (side["veg_type"], side["jain_friendly"], tuple(side["allergens"])) for side in SIDES}
    assert {tags["Jeera Rice"]} == in_the_dataset
    assert tags == {"Roti": ("veg", True, ("gluten",)), "Plain Rice": ("veg", True, ()), "Jeera Rice": ("veg", True, ())}
    assert max(side["prep_minutes"] for side in SIDES) < min(d["prep_minutes"] for d in DISHES)
    band = {place["id"]: place["price_band"] for place in PLACES}
    for level in set(band.values()):  # a side costs less than the dataset's cheapest Jeera Rice, which is a dish of its own
        cheapest = min(d["price"] for d in DISHES if d["name"].startswith("Jeera Rice") and band[d["restaurant_id"]] == level)
        assert all(20 <= side["price"] < cheapest for side in SIDES if band[side["restaurant_id"]] == level)


def test_the_curries_exist():
    assert CURRIES <= {d["name"].split(" (")[0] for d in DISHES}


# ---------- Loading ----------

def test_loading_adds_only_what_is_missing_and_changes_nothing():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        load_catalogue(db)
        assert (load_sides(db), load_sides(db)) == (345, 0)
        db.delete(db.get(Dish, "S0100"))
        db.get(Dish, "S0001").price = 999  # somebody changed it in the database
        db.commit()
        assert (load_sides(db), load_sides(db)) == (1, 0)
        assert db.get(Dish, "S0001").price == 999
        assert db.scalar(select(func.count()).select_from(Dish)) == 3345 and db.scalar(select(func.count()).select_from(Restaurant)) == 120


# ---------- By name ----------

@pytest.mark.parametrize("words", [{"roti"}, {"chapati"}, {"chawal"}, {"rice"}, {"plain", "rice"}, {"jeera", "chawal"}])
def test_asking_for_a_side(words):
    assert asked_for(words)


@pytest.mark.parametrize("words", [set(), {"lemon", "rice"}, {"jeera"}, {"plain"}, {"egg", "fried", "rice"}, {"roti", "sabzi"}, {"paratha"}])
def test_not_asking_for_a_side(words):
    assert asked_for(words) is None


@pytest.mark.parametrize("search, found", [
    ("roti", {"Roti"}), ("Rotis", {"Roti"}), ("chapati", {"Roti"}), ("Chapatis", {"Roti"}), ("chapatti", {"Roti"}),
    ("plain rice", {"Plain Rice"}), ("jeera rice", {"Jeera Rice"}), ("jeera chawal", {"Jeera Rice"}),
])
def test_everybody_can_find_a_side_by_name(client, login, search, found):
    answer = find(client, login("jain"), search)
    everywhere = {place["id"] for place in PLACES if place["city"] == "Bengaluru" and place["is_open"]}
    assert names(answer) == found and {place["id"] for place in answer["restaurants"]} == everywhere


@pytest.mark.parametrize("search", ["rice", "chawal"])
def test_rice_finds_the_rice_dishes_first_and_then_the_sides(client, login, search):
    answer = find(client, login("veg"), search)
    assert names(answer) >= {"Plain Rice", "Jeera Rice", "Lemon Rice"}
    only_sides = [all(dish["id"].startswith("S") for dish in place["dishes"]) for place in answer["restaurants"]]
    assert only_sides == sorted(only_sides) and {True, False} == set(only_sides)


def test_a_side_counts_for_no_number_of_a_restaurant(client, login):
    me = login()
    everything = {place["id"]: place["choice"] for place in client.get(URL, headers=me).json()["restaurants"]}
    for place in find(client, me, "rice")["restaurants"]:
        dishes = [d for d in place["dishes"] if d["id"].startswith("D")] or place["dishes"]
        assert place["choice"] == everything[place["id"]]
        assert place["price_from"] == min(d["price"] for d in dishes)
        assert place["eta_minutes"] == min(d["eta_minutes"] for d in dishes)


# ---------- The full menu ----------

def test_the_full_menu_ends_with_the_sides(client, login):
    menu = lambda **filters: client.get(f"{URL}/R001/menu", headers=login("veg", ["gluten"]), params=filters).json()["dishes"]
    assert [dish["name"] for dish in menu()[-3:]] == list(NAMES) and len(menu()) == 28
    assert [dish["allowed"] for dish in menu()[-3:]] == [False, True, True] and "gluten" in menu()[-3]["reason"]
    assert not any(dish["id"].startswith("S") for dish in menu(spice_max=1))


# ---------- All rules hold ----------

def test_the_rules_hold_for_sides_too(client, login):
    no_gluten = login("nonveg", ["gluten"])
    answer = find(client, no_gluten, "chapati")
    assert answer["restaurants"] == [] and answer["note"].startswith("Roti: Not allowed") and answer["refused_dish"]["name"] == "Roti"
    refused = client.post("/api/cart/items", headers=no_gluten, json={"dish_id": side_of("R001", "Roti")["id"]})
    assert refused.status_code == 403 and "gluten" in refused.json()["detail"]
    assert find(client, login("veg", ["sesame"]), "plain rice")["restaurants"] == []  # we cannot check sesame, so nothing is safe

    assert find(client, login(), "roti", max_price=19)["restaurants"] == []
    closed = next(place["id"] for place in PLACES if not place["is_open"])
    refused = client.post("/api/cart/items", headers=login(), json={"dish_id": side_of(closed, "Roti")["id"]})
    assert refused.status_code == 409 and "closed" in refused.json()["detail"]


def test_a_side_is_ordered_like_any_dish(client, login, shop):
    me, roti = login(), side_of("R001", "Roti")
    shop.add(me, "D0001")
    shop.add(me, roti["id"], 2)
    assert shop.cart(me)["total"] == 343 + 2 * roti["price"]
    other = client.post("/api/cart/items", headers=me, json={"dish_id": side_of("R002", "Roti")["id"]})
    assert other.status_code == 409  # one restaurant per cart
    order = shop.place(me, shop.preview_id(me)).json()["order"]
    assert [item["name"] for item in order["items"]] == ["Mysore Masala Dosa", "Roti"]
    again = client.post(f"/api/orders/{order['id']}/again", headers=me, json={"replace_cart": False}).json()
    assert again["added"] and again["changes"] == []
