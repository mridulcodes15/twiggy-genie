"""Searching restaurants and reading menus.

search_restaurants() and get_menu() are plain functions, so the MCP tools can call them too.
The routes at the bottom only connect them to URLs.
"""
import re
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


def search_restaurants(db: Session, user: User, filters: SearchFilters) -> SearchResponse:
    """Open restaurants in the user's city with at least one dish that passes every filter and is safe."""
    city = find_city(user.city)
    if city is None:
        return SearchResponse(restaurants=[], note=f"We do not deliver in {user.city} yet.")
    unknown = unknown_allergens(user)
    if unknown:
        return SearchResponse(restaurants=[], note="Our data has no information about "
                              f"{', '.join(unknown)}, so we cannot confirm any dish is safe for you.")

    query = (
        select(Restaurant)
        .where(Restaurant.city == city, Restaurant.is_open)
        .order_by(Restaurant.id)  # Postgres promises no order unless asked, and equal ratings keep this one
        .options(selectinload(Restaurant.dishes))  # fetch all dishes in one query, not one per restaurant
    )
    if filters.cuisine:
        query = query.where(func.lower(Restaurant.cuisine) == filters.cuisine.strip().lower())
    if filters.min_rating is not None:
        query = query.where(Restaurant.rating >= filters.min_rating)

    results = []
    for restaurant in db.scalars(query):
        travel = travel_minutes(restaurant, city, user.location)
        matches = [d for d in restaurant.dishes if _dish_matches(d, user, filters, travel)]
        if matches:
            results.append(SearchResult(
                **RestaurantOut.model_validate(restaurant).model_dump(),
                matching_dishes=len(matches),
                price_from=min(d.price for d in matches),
                eta_minutes=min(d.prep_minutes for d in matches) + travel,
                dishes=[_menu_dish(d, user, travel) for d in (matches if filters.dish else _best_rated(matches))],
            ))
    results.sort(key=lambda r: (-r.rating, r.eta_minutes))  # best rated first, then quickest
    return SearchResponse(restaurants=results, note=None if results else _why_nothing(db, user, city, filters))


def _why_nothing(db: Session, user: User, city: str, filters: SearchFilters) -> str:
    """If the dish exists here but is unsafe for this user, say that. It is not the same as "we don't have it"."""
    cuisines = db.scalars(select(Restaurant.cuisine).distinct().order_by(Restaurant.cuisine)).all()
    if filters.cuisine and filters.cuisine.strip().lower() not in [c.lower() for c in cuisines]:
        return f"There is no cuisine called {filters.cuisine}. We have {', '.join(cuisines)}."
    if filters.dish:
        for dish in db.scalars(select(Dish).join(Restaurant).where(Restaurant.city == city, Restaurant.is_open)):
            verdict = dish_allowed(dish, user)
            if _name_matches(dish, filters.dish) and not verdict.allowed:
                return f"{dish.name}: {verdict.reason}"
    return "Nothing matches these filters and is also safe for your diet and allergens."


def _best_rated(dishes: list[Dish]) -> list[Dish]:
    return sorted(dishes, key=lambda d: (-d.rating, d.price, d.id))[:DISHES_PER_RESTAURANT]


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
