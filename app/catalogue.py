"""Searching restaurants and reading menus.

search_restaurants() and get_menu() are plain functions, so the MCP tools can call them too.
The routes at the bottom only connect them to URLs.
"""
import re
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .auth import current_user
from .db import get_db
from .eta import find_city, travel_minutes
from .models import Dish, Restaurant, User
from .rules import dish_allowed, unknown_allergens
from .schemas import MenuDish, MenuFilters, MenuResponse, RestaurantOut, SearchFilters, SearchResponse, SearchResult

DISHES_PER_RESTAURANT = 3  # examples in a search without a dish name. The menu has them all.
SPICE_WORDS = ("not spicy", "mild", "medium spicy", "medium spicy", "spicy", "very spicy")  # for the levels 0 to 5
MEDIUM = 2  # offered to someone who wanted it spicy, if there is nothing spicier. Mild would be no answer.


def worth(rating: float, minutes: int) -> float:
    """For ranking: ten more minutes cost a tenth of a star. So 4.6 stars in 40 minutes beat 4.9 stars in 93."""
    return rating - minutes / 100


@dataclass
class Match:
    """An open restaurant, and its dishes that pass every filter and are safe for the user."""
    restaurant: Restaurant
    travel: int  # minutes
    dishes: list[Dish]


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
        travel = travel_minutes(restaurant, city, user.location)
        dishes = [d for d in restaurant.dishes if _dish_matches(d, user, filters, travel)]
        if dishes:
            matches.append(Match(restaurant, travel, dishes))
    return matches


def search_restaurants(db: Session, user: User, filters: SearchFilters) -> SearchResponse:
    """Open restaurants in the user's city with at least one dish that passes every filter and is safe."""
    if find_city(user.city) is None:
        return SearchResponse(restaurants=[], note=f"We do not deliver in {user.city} yet.")
    if unknown := unknown_allergens(user):
        return SearchResponse(restaurants=[], note="Our data has no information about "
                              f"{', '.join(unknown)}, so we cannot confirm any dish is safe for you.")

    results = []
    for match in find_matches(db, user, filters):
        shown = match.dishes if filters.dish or filters.restaurant_id else _best(match.dishes)
        results.append(SearchResult(
            **RestaurantOut.model_validate(match.restaurant).model_dump(),
            matching_dishes=len(match.dishes),
            price_from=min(d.price for d in match.dishes),
            eta_minutes=min(d.prep_minutes for d in match.dishes) + match.travel,
            dishes=[_menu_dish(d, user, match.travel) for d in shown],
        ))
    results.sort(key=lambda r: (-r.rating, r.eta_minutes))  # best rated first, then quickest
    return SearchResponse(restaurants=results) if results else _why_nothing(db, user, filters)


def _why_nothing(db: Session, user: User, filters: SearchFilters) -> SearchResponse:
    """An empty result with its reason. If the dish exists here but is unsafe for this user, say that. It is not the same as "we don't have it"."""
    if filters.restaurant_id:  # the reasons below are about the whole city
        place = db.get(Restaurant, filters.restaurant_id)
        return SearchResponse(restaurants=[], note=f"{place.name if place else 'This restaurant'} has nothing that fits "
                                                   "both your wishes and your food rules.")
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
        for dish in db.scalars(select(Dish).join(Restaurant).where(Restaurant.city == city, Restaurant.is_open)):
            verdict = dish_allowed(dish, user)
            if _name_matches(dish, filters.dish) and not verdict.allowed:
                travel = travel_minutes(dish.restaurant, city, user.location)
                return SearchResponse(restaurants=[], note=f"{dish.name}: {verdict.reason}",
                                      refused_dish=_menu_dish(dish, user, travel))
    return SearchResponse(restaurants=[],
                          note="I found nothing that fits both your wishes and your food rules.")


def _spiciest(db: Session, user: User, filters: SearchFilters) -> int:
    """The highest level that this user can have, if everything else they wanted stays as it is."""
    matches = find_matches(db, user, filters.model_copy(update={"spice_min": None}))
    return max((dish.spice_level for match in matches for dish in match.dishes), default=0)


def _best(dishes: list[Dish]) -> list[Dish]:
    """Of one restaurant, so the way to the user is the same for all of them."""
    return sorted(dishes, key=lambda d: (-worth(d.rating, d.prep_minutes), d.price, d.id))[:DISHES_PER_RESTAURANT]


def _spice_fits(dish: Dish, filters: SearchFilters | MenuFilters) -> bool:
    if filters.spice_min is not None and dish.spice_level < filters.spice_min:
        return False
    return filters.spice_max is None or dish.spice_level <= filters.spice_max


def _words(text: str) -> set[str]:
    """'Egg Biryanis (Large)' -> {'egg', 'biryani', 'large'}. The final s goes, so plurals match."""
    return {word.removesuffix("s") for word in re.findall(r"\w+", text.lower())}


def _name_matches(dish: Dish, search: str) -> bool:
    """Whole words, so 'egg' does not find 'Veggie Bowl'."""
    wanted = _words(search)
    return bool(wanted) and wanted <= _words(dish.name)  # <= means "is a subset of"


def _dish_matches(dish: Dish, user: User, filters: SearchFilters, travel: int) -> bool:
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
    """The menu. Dishes the user must not eat stay in the list, marked with the reason."""
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(404, "No restaurant with that id")
    travel = travel_minutes(restaurant, user.city, user.location)
    dishes = [_menu_dish(d, user, travel) for d in sorted(restaurant.dishes, key=lambda d: d.id)
              if _spice_fits(d, filters)]
    return MenuResponse(restaurant=RestaurantOut.model_validate(restaurant), dishes=dishes)


router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("", response_model=SearchResponse)
def search_route(filters: Annotated[SearchFilters, Query()],
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    return search_restaurants(db, user, filters)


@router.get("/{restaurant_id}/menu", response_model=MenuResponse)
def menu_route(restaurant_id: str, filters: Annotated[MenuFilters, Query()],
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    return get_menu(db, user, restaurant_id, filters)
