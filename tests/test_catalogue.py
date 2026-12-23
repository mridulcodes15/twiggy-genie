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
    return client.get(f"{URL}/{restaurant_id}/menu", headers=headers).json()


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


def test_menu_marks_unsafe_dishes_with_a_reason(client, login):
    dishes = {d["id"]: d for d in menu(client, login("veg", ["tree_nut"]), "R001")["dishes"]}
    assert len(dishes) == 25
    assert dishes["D0001"]["allowed"] and dishes["D0001"]["reason"] is None
    assert not dishes["D0002"]["allowed"] and "nonveg" in dishes["D0002"]["reason"]  # Chettinad Chicken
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


def test_other_searches_list_the_three_best_by_rating_and_time(client, login):
    headers = login("veg", ["peanut"])
    found = search(client, headers, max_price=400)
    for r in found:
        allowed = [d for d in menu(client, headers, r["id"])["dishes"] if d["allowed"] and d["price"] <= 400]
        value = [d["rating"] - d["eta_minutes"] / 100 for d in r["dishes"]]
        assert value == pytest.approx(sorted((d["rating"] - d["eta_minutes"] / 100 for d in allowed), reverse=True)[:3])


def test_a_quick_dish_beats_a_slightly_better_slow_one():
    assert worth(4.6, 40) > worth(4.9, 93)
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
