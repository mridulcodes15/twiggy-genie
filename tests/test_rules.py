import json
from typing import get_args

import pytest

from app.models import AllergenTag, Dish, User
from app.rules import dish_allowed
from app.seed import DATA_DIR


def dish(name="Some Dish", veg_type="veg", jain=False, allergens=()):
    return Dish(name=name, veg_type=veg_type, jain_friendly=jain, allergens=list(allergens))


def user(diet="nonveg", *allergens):
    return User(diet=diet, allergens=list(allergens))


@pytest.mark.parametrize("diet, veg, jain_veg, egg, nonveg", [
    ("veg", True, True, False, False),
    ("jain", False, True, False, False),
    ("eggetarian", True, True, True, False),
    ("nonveg", True, True, True, True),
    ("keto", False, False, False, False),  # a diet we do not know: refuse everything
])
def test_each_diet(diet, veg, jain_veg, egg, nonveg):
    u = user(diet)
    assert dish_allowed(dish(), u).allowed is veg
    assert dish_allowed(dish(jain=True), u).allowed is jain_veg
    assert dish_allowed(dish(veg_type="egg"), u).allowed is egg
    assert dish_allowed(dish(veg_type="nonveg"), u).allowed is nonveg


@pytest.mark.parametrize("word", ["peanut", "peanuts", "Peanuts", "groundnut", "nuts"])
def test_peanut_words(word):
    verdict = dish_allowed(dish(allergens=["peanut"]), user("veg", word))
    assert not verdict.allowed
    assert "peanut" in verdict.reason
    assert dish_allowed(dish(allergens=["dairy"]), user("veg", word)).allowed


@pytest.mark.parametrize("word", ["tree_nut", "tree nuts", "tree-nuts", "nuts", "cashew"])
def test_tree_nut_words(word):
    assert not dish_allowed(dish(allergens=["tree_nut"]), user("veg", word)).allowed


def test_tree_nut_does_not_block_peanut():
    assert dish_allowed(dish(allergens=["peanut"]), user("veg", "tree_nut")).allowed


@pytest.mark.parametrize("tag", get_args(AllergenTag))
def test_every_tag_in_the_dataset_can_be_blocked(tag):
    assert not dish_allowed(dish(allergens=[tag]), user("veg", tag)).allowed


def test_fish_is_found_by_name():
    fishy = user("nonveg", "fish")
    assert not dish_allowed(dish("Fish Fry (Large)", "nonveg"), fishy).allowed
    assert not dish_allowed(dish("Pomfret Tawa", "nonveg"), fishy).allowed
    assert dish_allowed(dish("Butter Chicken", "nonveg"), fishy).allowed
    assert dish_allowed(dish("Crab Masala", "nonveg", allergens=["shellfish"]), fishy).allowed


def test_seafood_means_fish_and_shellfish():
    u = user("nonveg", "seafood")
    assert not dish_allowed(dish("Fish Fry", "nonveg"), u).allowed
    assert not dish_allowed(dish("Crab Masala", "nonveg", allergens=["shellfish"]), u).allowed


def test_unknown_allergen_refuses_every_dish_and_says_why():
    verdict = dish_allowed(dish(), user("veg", "sesame"))
    assert not verdict.allowed
    assert "sesame" in verdict.reason


def test_a_refusal_is_false_in_an_if():
    assert not dish_allowed(dish(veg_type="nonveg"), user("veg"))
    assert dish_allowed(dish(), user("veg"))


def test_fish_allergy_on_the_real_data():
    rows = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
    blocked = [r["name"] for r in rows
               if not dish_allowed(dish(r["name"], r["veg_type"], r["jain_friendly"], r["allergens"]),
                                   user("nonveg", "fish"))]
    assert len(blocked) == 93
    assert all(name.startswith("Fish Fry") for name in blocked)
