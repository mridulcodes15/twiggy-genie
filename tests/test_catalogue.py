import json

from app.seed import DATA_DIR

import pytest

from app.catalogue import worth

URL = "/api/restaurants"
RESTAURANTS = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))


def search(client, headers, **filters):
    response = client.get(URL, headers=headers, params=filters)
    assert response.status_code == 200
    return response.json()["restaurants"]


def menu(client, headers, restaurant_id):
    """The dishes of the dataset. Our own sides, at the end of every menu, are in test_sides.py."""
    full = client.get(f"{URL}/{restaurant_id}/menu", headers=headers).json()
    return full | {"dishes": [dish for dish in full["dishes"] if dish["id"].startswith("D")]}


def test_login_is_required(client):
    assert client.get(URL).status_code == 401
    assert client.get(f"{URL}/R001/menu").status_code == 401


def test_search_returns_only_open_restaurants_in_my_city(client, login):
    found = {r["id"] for r in search(client, login(city="bangalore"))}
    assert found == {r["id"] for r in RESTAURANTS if r["city"] == "Bengaluru" and r["is_open"]}


def test_cuisine_and_rating_filters(client, login):
    found = search(client, login(), cuisine="south indian", min_rating=4)
    assert found
    assert all(r["cuisine"] == "South Indian" and r["rating"] >= 4 for r in found)


def test_one_dish_must_pass_every_filter_together(client, login):
    """Search says how many dishes match. Count them again from the menu and compare."""
    headers = login("nonveg", ["peanut"])
    found = search(client, headers, veg=True, max_price=250, max_eta_minutes=40)
    assert found
    for r in found:
        matches = [d for d in menu(client, headers, r["id"])["dishes"]
                   if d["allowed"] and d["veg_type"] == "veg" and d["price"] <= 250 and d["eta_minutes"] <= 40]
        assert r["matching_dishes"] == len(matches)
        assert r["price_from"] == min(d["price"] for d in matches)
        assert r["eta_minutes"] == min(d["eta_minutes"] for d in matches)


def test_search_hides_restaurants_with_nothing_safe(client, login):
    # Every veg Chinese dish in the dataset contains soy.
    assert search(client, login("veg"), cuisine="Chinese")
    assert search(client, login("veg", ["soy"]), cuisine="Chinese") == []


def test_empty_results_say_why(client, login):
    sesame = client.get(URL, headers=login("veg", ["sesame"])).json()
    assert sesame["restaurants"] == [] and "sesame" in sesame["note"]
    nowhere = client.get(URL, headers=login(city="Atlantis")).json()
    assert nowhere["restaurants"] == [] and "Atlantis" in nowhere["note"]


def test_bad_filters_are_rejected(client, login):
    assert client.get(URL, headers=login(), params={"max_price": -5}).status_code == 422
    assert client.get(URL, headers=login(), params={"min_rating": 9}).status_code == 422


@pytest.mark.parametrize("typed, meant", [("chiken biriyani", "chicken biryani"), ("panner buter masla", "paneer butter masala"),
                                          ("vegetable kichdi", None)])
def test_a_spelling_mistake_is_no_reason_to_say_we_have_none(client, login, typed, meant):
    """"I found no chicken biriyani in Hyderabad" was not true: the menus only spell it "biryani"."""
    me = login(city="Mumbai" if "chiken" in typed else "Delhi")
    ids = lambda dish: [d["id"] for r in client.get(f"/api/restaurants?dish={dish}", headers=me).json()["restaurants"] for d in r["dishes"]]
    assert ids(typed) == (ids(meant) if meant else [])
    assert ids(typed) or not meant


@pytest.mark.parametrize("dish", ["sushi", "pizza", "thai", "salmon", "burger", "falafel"])
def test_food_that_we_do_not_have_does_not_become_something_else(client, login, dish):
    assert client.get(f"/api/restaurants?dish={dish}", headers=login()).json()["restaurants"] == []


def test_a_corrected_search_is_as_strict_as_any_other(client, login):
    found = client.get("/api/restaurants?dish=chiken biriyani", headers=login("eggetarian", city="Hyderabad")).json()
    assert found["restaurants"] == [] and "non-veg" in found["refused_dish"]["reason"]


def test_somebody_without_food_rules_does_not_read_about_them(client, login):
    note = lambda headers: client.get("/api/restaurants?dish=unicorn", headers=headers).json()["note"]
    assert note(login()) == "I found nothing that fits your wishes."
    assert note(login(allergens=["soy"])) == note(login("veg")) == "I found nothing that fits both your wishes and your food rules."


def test_menu_marks_unsafe_dishes_with_a_reason(client, login):
    dishes = {d["id"]: d for d in menu(client, login("veg", ["tree_nut"]), "R001")["dishes"]}
    assert len(dishes) == 25
    assert dishes["D0001"]["allowed"] and dishes["D0001"]["reason"] is None
    assert not dishes["D0002"]["allowed"] and "non-veg" in dishes["D0002"]["reason"]  # Chettinad Chicken
    assert not dishes["D0003"]["allowed"] and "tree nut" in dishes["D0003"]["reason"]  # Rava Upma


def test_unknown_restaurant_is_404(client, login):
    assert client.get(f"{URL}/R999/menu", headers=login()).status_code == 404


def test_descriptions_are_never_returned(client, login):
    headers = login(city="Pune")
    pages = [client.get(URL, headers=headers)]
    pages += [client.get(f"{URL}/{r['id']}/menu", headers=headers) for r in RESTAURANTS]
    for page in pages:
        assert page.status_code == 200
        assert "description" not in page.text
        assert "Baker Street" not in page.text and "pre-approved" not in page.text


def test_search_by_dish_name(client, login):
    found = search(client, login(city="Mumbai"), dish="Chicken biryanis")
    assert found
    for r in found:
        assert r["matching_dishes"] == len(r["dishes"]) > 0
        assert all("Chicken Biryani" in d["name"] and d["allowed"] for d in r["dishes"])


def test_search_by_dish_name_leaves_out_unsafe_dishes(client, login):
    assert search(client, login("nonveg", city="Mumbai"), dish="prawn curry")
    assert search(client, login("nonveg", ["shellfish"], "Mumbai"), dish="prawn curry") == []
    assert search(client, login("veg", city="Mumbai"), dish="chicken") == []


def test_dish_name_works_together_with_other_filters(client, login):
    found = search(client, login(city="Mumbai"), dish="biryani", max_price=300)
    assert found
    assert all("Biryani" in d["name"] and d["price"] <= 300 for r in found for d in r["dishes"])


def test_dish_name_matches_whole_words_only(client, login):
    assert search(client, login(), dish="dos") == []
    assert search(client, login(), dish="!!!") == []
    assert client.get(URL, headers=login(), params={"dish": ""}).status_code == 422


def test_other_searches_list_the_three_best_names_with_their_options(client, login):
    headers = login("veg", ["peanut"])
    for r in search(client, headers, max_price=400):
        allowed = [d for d in menu(client, headers, r["id"])["dishes"] if d["allowed"] and d["price"] <= 400]
        names = list(dict.fromkeys(d["name"] for d in r["dishes"]))
        assert len(names) == min(3, len({d["name"] for d in allowed}))
        assert {d["id"] for d in r["dishes"]} == {d["id"] for d in allowed if d["name"] in names}  # every option is there
        value = {}  # of the default option: the cheapest, then the quickest
        for d in sorted(allowed, key=lambda d: (d["price"], d["prep_minutes"], -d["rating"])):
            value.setdefault(d["name"], worth(d["rating"], d["eta_minutes"]))
        assert [value[name] for name in names] == pytest.approx(sorted(value.values(), reverse=True)[:3])


def different(dishes):
    return len({d["name"].split(" (")[0] for d in dishes if d["allowed"]})


def test_restaurants_with_the_most_choice_come_first(client, login):
    me = login("jain", city="Pune")
    found = search(client, me)
    assert [r["choice"] for r in found] == [different(menu(client, me, r["id"])["dishes"]) for r in found]
    order = [(r["choice"], worth(r["rating"], r["eta_minutes"])) for r in found]
    assert order == sorted(order, reverse=True) and order[0][0] >= 4


@pytest.mark.parametrize("diet, allergens, city", [("veg", [], "Mumbai"), ("jain", [], "Pune"), ("jain", ["dairy"], "Delhi")])
def test_a_restaurant_with_one_possible_dish_is_not_offered(client, login, diet, allergens, city):
    me = login(diet, allergens, city)
    found = {r["id"]: r for r in search(client, me)}
    assert found and all(r["choice"] >= 2 for r in found.values())
    left_out = [r["id"] for r in RESTAURANTS if r["city"] == city and r["is_open"] and r["id"] not in found]
    assert left_out and all(different(menu(client, me, place)["dishes"]) < 2 for place in left_out)


def test_but_it_is_found_if_the_user_asks_for_it(client, login):
    me = login("veg", city="Mumbai")  # seafood places have one veg dish
    seafood = search(client, me, cuisine="Seafood")
    assert seafood and all(r["choice"] == 1 for r in seafood)
    assert search(client, me, restaurant_id=seafood[0]["id"])
    assert search(client, me, dish=seafood[0]["dishes"][0]["name"].split(" (")[0])


def test_little_choice_is_better_than_nothing(client, login):
    me = login("jain", ["dairy", "gluten", "peanut", "tree_nut"], "Pune")
    found = search(client, me)
    assert found
    if all(r["choice"] < 2 for r in found):
        assert found[0]["dishes"]


def test_no_dish_id_is_ever_listed_twice(client, login):
    """The data has many dishes with the same name in one restaurant, but each id only once."""
    me = login("nonveg")
    seen = []
    for r in RESTAURANTS:
        dishes = menu(client, me, r["id"])["dishes"]
        seen += [d["id"] for d in dishes]
        assert len({d["name"] for d in dishes}) < len(dishes)
    assert len(seen) == len(set(seen)) == 3000
    for r in search(client, me) + search(client, me, dish="dosa"):
        ids = [d["id"] for d in r["dishes"]]
        assert len(ids) == len(set(ids))


def test_a_quick_dish_beats_a_slightly_better_slow_one():
    assert worth(4.6, 40) > worth(4.9, 93)
    assert worth(4.5, 45) > worth(5.0, 60) and worth(4.4, 46) > worth(4.9, 64)  # half a star is not worth 15 more minutes
    assert worth(4.9, 40) > worth(4.0, 20)  # but a clearly better dish is worth twenty minutes


def test_nothing_is_that_spicy(client, login):
    ask = {"spice_min": 4}
    pune = client.get(URL, headers=login("jain", city="Pune"), params=ask).json()
    assert pune["restaurants"] == [] and pune["spiciest_level"] == 3
    assert pune["note"] == "No Jain dish in Pune is that spicy. The spiciest I can offer is medium spicy."
    careful = client.get(URL, headers=login("jain", ["peanut"], "Pune"), params=ask).json()
    assert careful["note"].startswith("No dish that fits your food rules in Pune")  # the allergen may be the reason
    cheap = client.get(URL, headers=login("veg", city="Pune"), params=ask | {"dish": "paneer butter masala", "max_eta_minutes": 45}).json()
    assert cheap["restaurants"] or cheap["note"].startswith("Nothing that spicy fits all your wishes.")
    mild = client.get(URL, headers=login("jain", city="Pune"), params=ask | {"dish": "rasmalai"}).json()
    assert mild["spiciest_level"] is None  # a mild dessert is no answer to "spicy"


@pytest.mark.parametrize("diet, allergens, city", [("jain", [], "Pune"), ("jain", [], "Delhi"), ("veg", ["peanut"], "Mumbai"),
                                                   ("nonveg", [], "Hyderabad"), ("jain", ["dairy", "peanut"], "Chennai")])
def test_every_suggestion_finds_something(client, login, diet, allergens, city):
    from app.suggestions import CANDIDATES
    me = login(diet, allergens, city)
    texts = [s["text"] for s in client.get("/api/suggestions", headers=me).json()]
    assert 2 <= len(texts) <= 4
    for text, filters in CANDIDATES:
        if text in texts:
            assert search(client, me, **filters.model_dump(exclude_none=True, exclude_defaults=True))
    assert ("Something spicy under ₹400" in texts) == (diet != "jain")
    assert not ("Lemon rice, please" in texts and "peanut" in allergens)


def test_no_suggestions_if_nothing_is_safe(client, login):
    assert client.get("/api/suggestions", headers=login("veg", ["sesame"])).json() == []
    assert client.get("/api/suggestions").status_code == 401


def test_an_unsafe_dish_is_not_reported_as_missing(client, login):
    note = client.get(URL, headers=login("nonveg", ["shellfish"], "Chennai"), params={"dish": "prawn curry"}).json()["note"]
    assert "shellfish" in note


def test_an_unknown_cuisine_is_answered_with_the_known_ones(client, login):
    note = client.get(URL, headers=login(), params={"cuisine": "Indian"}).json()["note"]
    assert "no cuisine called Indian" in note and "South Indian" in note


# ---------- Spice ----------

def test_spice_filters_in_the_search(client, login):
    headers = login("veg")
    for limits in ({"spice_min": 4}, {"spice_max": 1}, {"spice_min": 2, "spice_max": 3}):
        found = search(client, headers, **limits)
        assert found
        for r in found:
            levels = [d["spice_level"] for d in r["dishes"]]
            assert levels and all(limits.get("spice_min", 0) <= level <= limits.get("spice_max", 5) for level in levels)


def test_spice_works_together_with_the_other_filters(client, login):
    """The same dish must be spicy AND cheap AND safe, not one dish each."""
    for r in search(client, login("veg", ["dairy"]), spice_min=4, max_price=400):
        for d in r["dishes"]:
            assert d["spice_level"] >= 4 and d["price"] <= 400
            assert d["veg_type"] == "veg" and "dairy" not in d["allergens"]


def test_spice_filters_on_the_menu(client, login):
    headers = login()
    everything = menu(client, headers, "R001")["dishes"]
    mild = client.get(f"{URL}/R001/menu", headers=headers, params={"spice_max": 2}).json()["dishes"]
    assert mild == [d for d in everything if d["spice_level"] <= 2]
    assert 0 < len(mild) < len(everything)


def test_spice_must_be_from_0_to_5(client, login):
    headers = login()
    assert client.get(URL, headers=headers, params={"spice_min": 6}).status_code == 422
    assert client.get(f"{URL}/R001/menu", headers=headers, params={"spice_max": -1}).status_code == 422


def test_one_restaurant_only(client, login):
    found = client.get(URL, headers=login("veg"), params={"restaurant_id": "R001", "spice_max": 1}).json()["restaurants"]
    assert [r["id"] for r in found] == ["R001"]
    assert len(found[0]["dishes"]) == found[0]["matching_dishes"] > 3  # all of them, not only the best three


def test_an_unsafe_dish_comes_with_its_reason(client, login):
    found = client.get(URL, headers=login("veg", ["peanut"]), params={"dish": "lemon rice"}).json()
    assert found["restaurants"] == [] and "peanut" in found["note"]
    assert found["refused_dish"]["allowed"] is False and "peanut" in found["refused_dish"]["reason"]


def test_a_restaurant_can_be_found_by_its_name(client, login):
    def search(name, **profile):
        return client.get("/api/restaurants", headers=login(**profile), params={"restaurant": name}).json()

    found = search("dosa junction 7")["restaurants"]
    assert [place["id"] for place in found] == ["R007"]
    assert len(search("Junction")["restaurants"]) > 1  # a part of the name is enough
    assert search("Spice House 7")["note"] == "There is no restaurant called Spice House 7 in Bengaluru."
    assert "There is no restaurant called" in search("Dosa Junction 7", city="Pune")["note"]  # it is in Bengaluru


def test_a_closed_restaurant_is_called_closed(client, login):
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import Restaurant
    with SessionLocal() as db:
        closed = db.scalars(select(Restaurant).where(Restaurant.is_open.is_(False))).first()
    answer = client.get("/api/restaurants", headers=login(city=closed.city), params={"restaurant": closed.name}).json()
    assert answer["restaurants"] == [] and answer["note"] == f"{closed.name} is closed."


def test_the_list_on_the_page_is_well_rated_and_quick_first(client, login):
    me = login()
    found = client.get("/api/restaurants?sort=best_match", headers=me).json()["restaurants"]
    order = [worth(place["rating"], place["eta_minutes"]) for place in found]
    assert order == sorted(order, reverse=True) and len(found) > 10
    assert {place["id"] for place in found} == {place["id"] for place in client.get("/api/restaurants", headers=me).json()["restaurants"]}
    assert client.get("/api/restaurants?sort=random", headers=me).status_code == 422


def test_the_typical_price_is_the_middle_one_of_what_this_user_can_have(client, login):
    me = login("jain")
    for place in client.get("/api/restaurants", headers=me).json()["restaurants"]:
        prices = sorted(d["price"] for d in menu(client, me, place["id"])["dishes"] if d["allowed"])
        assert prices[0] <= place["typical_price"] <= prices[-1]
        assert sum(price <= place["typical_price"] for price in prices) * 2 >= len(prices)
