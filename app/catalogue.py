"""Searching restaurants and reading menus.

search_restaurants() and get_menu() are plain functions, so the MCP tools can call them too.
The routes at the bottom only connect them to URLs.
"""
import re
from dataclasses import dataclass
from difflib import get_close_matches
from statistics import median
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .auth import current_user
from .db import get_db
from .eta import find_city, travel_minutes
from .models import Dish, Restaurant, User
from .rules import dish_allowed, unknown_allergens
from .schemas import ListFilters, MenuDish, MenuFilters, MenuResponse, RestaurantOut, SearchFilters, SearchResponse, SearchResult
from .sides import asked_for, is_side

DISHES_PER_RESTAURANT = 3  # examples in a search without a dish name. The menu has them all.
MIN_CHOICE = 2  # different dishes. A restaurant with less for this user is not offered, unless they asked for it.
SPICE_WORDS = ("not spicy", "mild", "medium spicy", "medium spicy", "spicy", "very spicy")  # for the levels 0 to 5
MEDIUM = 2  # offered to someone who wanted it spicy, if there is nothing spicier. Mild would be no answer.


MINUTES_PER_STAR = 28  # so 15 minutes count a little more than half a star


def worth(rating: float, minutes: int) -> float:
    """For ranking. Of two dishes that are about equally good, the one that is 15 minutes quicker wins: 4.5 stars in 45
    minutes beat 5.0 stars in 60. A clearly better dish is still worth the wait."""
    return rating - minutes / MINUTES_PER_STAR


def base_name(name: str) -> str:
    """'Idli Sambar (Large)' -> 'Idli Sambar'"""
    return name.split(" (")[0]


def by_name(dishes: list) -> list[list]:
    """The data has several dishes with the same name in one restaurant, with another price, time or spice level.
    For people they are one dish with options. The first of each group is the default: the cheapest, then the quickest."""
    groups = {}
    for dish in sorted(dishes, key=lambda d: (d.price, d.prep_minutes, -d.rating, d.id)):
        groups.setdefault(dish.name, []).append(dish)
    return list(groups.values())


def option_label(dish: Dish, travel: int | None) -> str | None:
    """'₹272, 16 min' tells same-named dishes apart. None if this restaurant has only one dish with the name."""
    group = [d for d in dish.restaurant.dishes if d.name == dish.name]
    if len(group) == 1:
        return None
    parts = [f"₹{dish.price}"]
    if travel is not None:
        parts.append(f"{dish.prep_minutes + travel} min")
    if len({SPICE_WORDS[d.spice_level] for d in group}) > 1:
        parts.append(SPICE_WORDS[dish.spice_level])
    return ", ".join(parts)


@dataclass
class Match:
    """An open restaurant, and its dishes that pass every filter and are safe for the user."""
    restaurant: Restaurant
    travel: int  # minutes
    dishes: list[Dish]
    choice: int  # how many different dishes this user can have here at all. Sizes and options count once.


def find_matches(db: Session, user: User, filters: SearchFilters) -> list[Match]:
    city = find_city(user.city)
    if city is None or unknown_allergens(user):
        return []
    query = (
        select(Restaurant)
        .where(Restaurant.city == city, Restaurant.is_open)
        .order_by(Restaurant.id)  # Postgres promises no order unless asked, and equal ratings keep this one
        .options(selectinload(Restaurant.dishes))  # fetch all dishes in one query, not one per restaurant
    )
    if filters.restaurant_id:
        query = query.where(Restaurant.id == filters.restaurant_id)
    if filters.cuisine:
        query = query.where(func.lower(Restaurant.cuisine) == filters.cuisine.strip().lower())
    if filters.min_rating is not None:
        query = query.where(Restaurant.rating >= filters.min_rating)

    matches = []
    for restaurant in db.scalars(query):
        if filters.restaurant and not _is_called(restaurant, filters.restaurant):
            continue
        travel = travel_minutes(restaurant, city, user.location)
        dishes = [d for d in restaurant.dishes if _dish_matches(d, user, filters, travel)]
        if dishes:
            choice = len({base_name(d.name) for d in restaurant.dishes if not d.is_side and dish_allowed(d, user).allowed})
            matches.append(Match(restaurant, travel, dishes, choice))
    if filters.dish or filters.cuisine or filters.restaurant or filters.restaurant_id:
        return matches  # they asked for exactly this
    return [match for match in matches if match.choice >= MIN_CHOICE] or matches  # better little than nothing


def search_restaurants(db: Session, user: User, filters: SearchFilters) -> SearchResponse:
    """Open restaurants in the user's city with at least one dish that passes every filter and is safe.
    Those where the user can have the most different dishes come first, then the best by rating and delivery time."""
    answer = _search(db, user, filters)
    if not answer.restaurants and filters.dish and (dish := _as_on_the_menus(db, filters.dish)):
        answer = _search(db, user, filters.model_copy(update={"dish": dish}))
    answer.usual_budget = user.budget  # an MCP client cannot see the profile, so it learns the budget here
    return answer


def _search(db: Session, user: User, filters: SearchFilters) -> SearchResponse:
    if find_city(user.city) is None:
        return SearchResponse(restaurants=[], note=f"We do not deliver in {user.city} yet.")
    if unknown := unknown_allergens(user):
        return SearchResponse(restaurants=[], note="Our data has no information about "
                              f"{', '.join(unknown)}, so we cannot confirm any dish is safe for you.")

    results = []
    for match in find_matches(db, user, filters):
        shown = match.dishes if filters.dish or filters.restaurant_id else _best(match.dishes)
        counted = [d for d in match.dishes if not d.is_side] or match.dishes  # a cheap and quick roti says little about a place
        results.append(SearchResult(
            **RestaurantOut.model_validate(match.restaurant).model_dump(),
            matching_dishes=len(match.dishes),
            price_from=min(d.price for d in counted),
            typical_price=round(median(d.price for d in counted)),
            eta_minutes=min(d.prep_minutes for d in counted) + match.travel,
            choice=match.choice,
            dishes=[_menu_dish(d, user, match.travel) for d in shown],
        ))
    results.sort(key=lambda r: (_only_sides(r), -r.choice, -worth(r.rating, r.eta_minutes)))
    return SearchResponse(restaurants=results) if results else _why_nothing(db, user, filters)


def _only_sides(place: SearchResult) -> bool:
    """For "rice", the places that have a rice dish of their own come first, in the same order as without the sides."""
    return all(is_side(dish.id) for dish in place.dishes)


def _as_on_the_menus(db: Session, search: str) -> str | None:
    """'chiken biriyani' -> 'chicken biryani'. None if there is nothing to correct.
    Only words that are on no menu change, and only long ones: a short one is too easily close to another dish, as "thai" is
    to "thali". The corrected search goes through the same safety checks."""
    if asked_for(word_set(search)):  # "chapati" is no mistake, even if this user can't have one
        return None
    known = set().union(*(word_set(name) for name in db.scalars(select(Dish.name).where(Dish.id.startswith("D")).distinct())))
    words = sorted(word_set(search))
    corrected = [(get_close_matches(word, known, n=1, cutoff=0.83) or [word])[0] if word not in known and len(word) >= 5 else word
                 for word in words]
    return " ".join(corrected) if corrected != words else None


def _all(user: User) -> str:
    """Somebody who eats everything has no food rules, and should not read about them."""
    return "both your wishes and your food rules" if user.diet != "nonveg" or user.allergens else "your wishes"


def _why_nothing(db: Session, user: User, filters: SearchFilters) -> SearchResponse:
    """An empty result with its reason. If the dish exists here but is unsafe for this user, say that. It is not the same as "we don't have it"."""
    if filters.restaurant_id:  # the reasons below are about the whole city
        place = db.get(Restaurant, filters.restaurant_id)
        return SearchResponse(restaurants=[], note=f"{place.name if place else 'This restaurant'} has nothing that fits {_all(user)}.")
    if filters.restaurant:
        places = [r for r in db.scalars(select(Restaurant).where(Restaurant.city == find_city(user.city)))
                  if _is_called(r, filters.restaurant)]
        if not places:
            return SearchResponse(restaurants=[], note=f"There is no restaurant called {filters.restaurant} in {user.city}.")
        if not any(place.is_open for place in places):
            return SearchResponse(restaurants=[], note=f"{places[0].name} is closed.")
    cuisines = db.scalars(select(Restaurant.cuisine).distinct().order_by(Restaurant.cuisine)).all()
    if filters.cuisine and filters.cuisine.strip().lower() not in [c.lower() for c in cuisines]:
        return SearchResponse(restaurants=[], note=f"There is no cuisine called {filters.cuisine}. "
                                                   f"We have {', '.join(cuisines)}.")
    if filters.spice_min and (level := _spiciest(db, user, filters)) >= MEDIUM:
        if _spiciest(db, user, SearchFilters()) < filters.spice_min:
            kind = "Jain dish" if user.diet == "jain" and not user.allergens else "dish that fits your food rules"
            reason = f"No {kind} in {user.city} is that spicy."
        else:
            reason = "Nothing that spicy fits all your wishes."
        return SearchResponse(restaurants=[], note=f"{reason} The spiciest I can offer is {SPICE_WORDS[level]}.",
                              spiciest_level=level)
    if filters.dish:
        city = find_city(user.city)
        for dish in db.scalars(select(Dish).join(Restaurant).where(Restaurant.city == city, Restaurant.is_open)
                               .order_by(Dish.id)):
            verdict = dish_allowed(dish, user)
            if _name_matches(dish, filters.dish) and not verdict.allowed:
                travel = travel_minutes(dish.restaurant, city, user.location)
                return SearchResponse(restaurants=[], note=f"{dish.name}: {verdict.reason}",
                                      refused_dish=_menu_dish(dish, user, travel))
    return SearchResponse(restaurants=[], note=f"I found nothing that fits {_all(user)}.")


def _spiciest(db: Session, user: User, filters: SearchFilters) -> int:
    """The highest level that this user can have, if everything else they wanted stays as it is."""
    matches = find_matches(db, user, filters.model_copy(update={"spice_min": None}))
    return max((dish.spice_level for match in matches for dish in match.dishes), default=0)


def _best(dishes: list[Dish]) -> list[Dish]:
    """Of one restaurant, so the way to the user is the same for all of them. Each comes with all its options."""
    groups = sorted(by_name(dishes), key=lambda group: -worth(group[0].rating, group[0].prep_minutes))
    return [dish for group in groups[:DISHES_PER_RESTAURANT] for dish in group]


def _spice_fits(dish: Dish, filters: SearchFilters | MenuFilters) -> bool:
    if filters.spice_min is not None and dish.spice_level < filters.spice_min:
        return False
    return filters.spice_max is None or dish.spice_level <= filters.spice_max


def word_set(text: str) -> set[str]:
    """'Egg Biryanis (Large)' -> {'egg', 'biryani', 'large'}. The final s goes, so plurals match."""
    return {word.removesuffix("s") for word in re.findall(r"\w+", text.lower())}


def _name_matches(dish: Dish, search: str) -> bool:
    """Whole words, so 'egg' does not find 'Veggie Bowl'. A side is found only by somebody who asks for exactly that."""
    side = asked_for(word_set(search))
    if dish.is_side and not side:
        return False
    wanted = side or word_set(search)  # side: 'chawal' has become 'rice'
    return bool(wanted) and wanted <= word_set(dish.name)  # <= means "is a subset of"


def _is_called(restaurant: Restaurant, search: str) -> bool:
    """'spice house 64' finds 'Spice House 64', and 'spice house' finds every Spice House."""
    wanted = word_set(search)
    return bool(wanted) and wanted <= word_set(restaurant.name)


def _dish_matches(dish: Dish, user: User, filters: SearchFilters, travel: int) -> bool:
    if dish.is_side and not filters.dish:
        return False
    if filters.dish and not _name_matches(dish, filters.dish):
        return False
    if filters.veg and dish.veg_type != "veg":
        return False
    if filters.max_price is not None and dish.price > filters.max_price:
        return False
    if filters.max_eta_minutes is not None and dish.prep_minutes + travel > filters.max_eta_minutes:
        return False
    return _spice_fits(dish, filters) and dish_allowed(dish, user).allowed


def _menu_dish(dish: Dish, user: User, travel: int | None) -> MenuDish:
    verdict = dish_allowed(dish, user)
    return MenuDish(
        id=dish.id, name=dish.name, veg_type=dish.veg_type, jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level, allergens=dish.allergens, price=dish.price,
        prep_minutes=dish.prep_minutes, rating=dish.rating,
        eta_minutes=None if travel is None else dish.prep_minutes + travel,
        allowed=verdict.allowed, reason=verdict.reason,
    )


def get_menu(db: Session, user: User, restaurant_id: str, filters: MenuFilters = MenuFilters()) -> MenuResponse:
    """The menu. Dishes the user must not eat stay in the list, marked with the reason.
    The sides are at the end. With a filter they are left out: "something mild" is not a wish for plain rice."""
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(404, "No restaurant with that id")
    travel = travel_minutes(restaurant, user.city, user.location)
    dishes = [_menu_dish(d, user, travel) for d in sorted(restaurant.dishes, key=lambda d: d.id)
              if _spice_fits(d, filters) and not (d.is_side and filters != MenuFilters())]
    return MenuResponse(restaurant=RestaurantOut.model_validate(restaurant), dishes=dishes)


router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("", response_model=SearchResponse)
def search_route(filters: Annotated[ListFilters, Query()],
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    answer = search_restaurants(db, user, filters)
    if filters.sort == "best_match":
        answer.restaurants.sort(key=lambda place: (_only_sides(place), -worth(place.rating, place.eta_minutes)))
    return answer


@router.get("/{restaurant_id}/menu", response_model=MenuResponse)
def menu_route(restaurant_id: str, filters: Annotated[MenuFilters, Query()],
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    return get_menu(db, user, restaurant_id, filters)
