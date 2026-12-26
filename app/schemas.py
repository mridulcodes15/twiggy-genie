"""Shapes of the JSON going in and out. Pydantic rejects anything that does not fit."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, computed_field, field_validator,
                      model_validator)

from .eta import CITY_CENTRES, find_city
from .models import AllergenTag, VegType
from .rules import unknown_allergens

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
NewAllergen = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=40)]


class Profile(BaseModel):
    diet: Diet  # no default: guessing someone's diet is unsafe
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1, max_length=80)
    address: str = Field(default="", max_length=300)
    budget: int = Field(default=500, gt=0, le=100_000)

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, values: list[str]) -> list[str]:
        """' Peanuts ', 'peanuts' and '' become ['peanuts'], so matching is reliable."""
        return sorted({v.strip().lower() for v in values if v.strip()})

    @field_validator("city")
    @classmethod
    def clean_city(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("city cannot be blank")
        return value


def _served_city(value: str) -> str:
    if (city := find_city(value)) is None:
        raise ValueError(f"we deliver only in {', '.join(CITY_CENTRES)}")
    return city


ServedCity = Annotated[str, AfterValidator(_served_city)]


class ProfileChange(BaseModel):
    """What is left out stays as it is. Allergens are added and removed one by one, never as a whole list."""
    model_config = ConfigDict(extra="forbid")

    diet: Diet | None = None
    city: ServedCity | None = None
    address: str | None = Field(default=None, max_length=300)
    budget: int | None = Field(default=None, gt=0, le=100_000)
    add_allergens: list[NewAllergen] = Field(default_factory=list, max_length=20)
    remove_allergens: list[NewAllergen] = Field(default_factory=list, max_length=20)


class RestrictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # so that "remove": [...] is an error, not silently ignored

    allergens: list[NewAllergen] = Field(default_factory=list, max_length=20)
    diet: Diet | None = None


class UnsafeOrder(BaseModel):
    order_id: int
    problem: str  # which dish, and why
    can_cancel: bool


class RestrictionResponse(BaseModel):
    diet: Diet
    allergens: list[str]
    unknown_allergens: list[str]  # our data cannot check these, so now every dish is refused
    cart_problems: list[str]  # dishes in the cart that are no longer allowed
    unsafe_orders: list[UnsafeOrder]  # orders on their way with a dish that is no longer allowed


class Location(BaseModel):
    # allow_inf_nan=False: "not a number" would otherwise slip past both range checks.
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)

    @field_validator("latitude", "longitude")
    @classmethod
    def round_to_100_m(cls, value: float) -> float:
        """Close enough for a delivery time, and we do not keep somebody's exact position."""
        return round(value, 3)


class NewUser(BaseModel):
    """The two questions at the start of the web app: what do you eat, and where are you? Neither has a default."""
    model_config = ConfigDict(extra="forbid")

    diet: Diet
    allergens: list[NewAllergen] = Field(default_factory=list, max_length=20)
    city: ServedCity | None = None
    location: Location | None = None  # instead of the city
    address: str = Field(default="", max_length=300)
    budget: int = Field(default=0, ge=0, le=100_000)  # 0: not asked, so Genie never says "above your usual budget"

    @field_validator("allergens")
    @classmethod
    def sort_allergens(cls, values: list[str]) -> list[str]:
        return sorted(set(values))

    @model_validator(mode="after")
    def one_place(self):
        if (self.city is None) == (self.location is None):
            raise ValueError("send a city or a location")
        return self


class NewEmail(BaseModel):
    email: EmailStr


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)

    @field_validator("password")
    @classmethod
    def fits_bcrypt(cls, value: str) -> str:
        if len(value.encode()) > 72:
            raise ValueError("password is too long (72 bytes max)")
        return value


class SignupRequest(Credentials, NewUser):
    pass


class TokenResponse(BaseModel):
    token: str


class ProfileResponse(Profile):
    model_config = ConfigDict(from_attributes=True)  # can be built from a User row

    id: int
    email: str | None
    budget: int  # 0 if they never named one
    latitude: float | None
    longitude: float | None
    is_demo: bool

    @computed_field
    @property
    def unknown_allergens(self) -> list[str]:
        """Allergens that our data says nothing about. While there is one, every dish is refused."""
        return unknown_allergens(self)


class ChangedProfile(ProfileResponse):
    unsafe_orders: list[UnsafeOrder]  # orders on their way with a dish that is no longer allowed


class DemoSession(TokenResponse):
    expires_at: datetime


# ---------- Restaurants and menus ----------
# There is no description field anywhere here: some descriptions hold prompt injections.

class RestaurantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    open_hours: str
    is_open: bool


# Each input has one definition here, shared by the REST routes and the MCP tools.
DishName = Annotated[str, Field(min_length=1, max_length=100, description="Dish name, for example 'chicken biryani'. "
                                "Every word must be in the name.")]
Cuisine = Annotated[str, Field(description="South Indian, North Indian, Chinese, Biryani, Street Food, Healthy, "
                               "Desserts or Seafood.")]
VegOnly = Annotated[bool, Field(description="True: only count vegetarian dishes.")]
MaxPrice = Annotated[int, Field(gt=0, description="Highest price of one dish, in rupees.")]
SpiceMin = Annotated[int, Field(ge=0, le=5, description="Lowest spice level, 0 to 5. Spicy means 4, medium 2.")]
SpiceMax = Annotated[int, Field(ge=0, le=5, description="Highest spice level. Mild means 1, medium 3.")]
RestaurantId = Annotated[str, Field(description="Only this restaurant, for example R001.")]
MinRating = Annotated[float, Field(ge=0, le=5, description="Lowest restaurant rating.")]
MaxEta = Annotated[int, Field(gt=0, description="Longest delivery time in minutes, cooking + travel.")]


RestaurantName = Annotated[str, Field(min_length=1, max_length=80, description="Only if the user names a restaurant.")]


class SearchFilters(BaseModel):
    restaurant: RestaurantName | None = None
    restaurant_id: RestaurantId | None = None
    dish: DishName | None = None
    cuisine: Cuisine | None = None
    veg: VegOnly = False
    max_price: MaxPrice | None = None
    min_rating: MinRating | None = None
    max_eta_minutes: MaxEta | None = None
    spice_min: SpiceMin | None = None
    spice_max: SpiceMax | None = None


class ListFilters(SearchFilters):
    """For the list on the web page. An order that can be said in five words: well rated and quick first."""
    sort: Literal["best_match"] | None = None  # None: the order of the MCP tool, which counts the choice of dishes first


class MenuFilters(BaseModel):
    spice_min: SpiceMin | None = None
    spice_max: SpiceMax | None = None


class MenuDish(BaseModel):
    id: str
    name: str
    veg_type: VegType
    jain_friendly: bool
    spice_level: int
    allergens: list[AllergenTag]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int | None  # None: the restaurant does not deliver to the user's city
    allowed: bool  # False: this user must not eat it, and reason says why
    reason: str | None


class MenuResponse(BaseModel):
    restaurant: RestaurantOut
    dishes: list[MenuDish]


class SearchResult(RestaurantOut):
    # Sides count only in matching_dishes and dishes, and for the numbers below only if nothing else was found: see sides.py.
    matching_dishes: int  # dishes that fit the filters AND are safe for this user
    price_from: int  # cheapest matching dish
    typical_price: int  # the middle one of the matching dishes: half of them cost less, half cost more
    eta_minutes: int  # quickest matching dish + travel
    choice: int  # how many different dishes this user can have here. Sizes and options of one dish count once.
    dishes: list[MenuDish]  # all matching ones for a dish name or one restaurant, otherwise the best three names by
    # rating and time. The same name can appear more than once: options with another price, time or spice level.


class SearchResponse(BaseModel):
    usual_budget: int = Field(default=0, description="What this user normally spends on one whole order, in rupees. "
                              "Stay within it, or ask before you go above it. 0: they never named one.")
    restaurants: list[SearchResult]
    note: str | None = None  # says why the list is empty
    refused_dish: MenuDish | None = None  # the list is empty because this dish is not safe for the user
    spiciest_level: int | None = None  # the list is empty because nothing is that spicy. This level has something.


class Suggestion(BaseModel):
    text: str  # the message that a tap sends
    dish: str  # an example of what it finds, for the picture
    cuisine: str


# ---------- Cart ----------

MAX_QUANTITY = 50  # of one dish in one cart: enough for an office, stops typos like 1000


# Never a name: one restaurant can have several dishes with the same name.
DishId = Annotated[str, Field(description="A dish id such as D0001 (S0001 for a side), from get_menu or search_restaurants.")]
Quantity = Annotated[int, Field(ge=1, le=MAX_QUANTITY)]

NewQuantity = Annotated[int, Field(ge=0, le=MAX_QUANTITY, description="The new quantity. 0 removes the dish.")]


class AddToCart(BaseModel):
    dish_id: DishId
    quantity: Quantity = 1


class ChangeQuantity(BaseModel):
    quantity: Quantity


class CartLine(BaseModel):
    dish_id: str
    name: str
    option: str | None  # "₹272, 16 min", if this restaurant has several dishes with this name
    veg_type: VegType
    jain_friendly: bool
    allergens: list[AllergenTag]
    spice_level: int  # so that "less spicy" has something to compare with
    rating: float
    unit_price: int
    quantity: int
    line_total: int
    problem: str | None  # why this dish cannot be ordered, for example after a new allergen in the profile


class CartResponse(BaseModel):
    restaurant: RestaurantOut | None  # None when the cart is empty
    items: list[CartLine]
    total: int
    eta_minutes: int | None
    problems: list[str]  # anything here means this cart cannot be ordered as it is


# ---------- Preview and orders ----------

MaxTotal = Annotated[int, Field(gt=0, description="Refuse if the whole cart costs more than this, in rupees.")]


class PreviewRequest(BaseModel):
    max_total: MaxTotal | None = None


class PreviewResponse(BaseModel):
    cart: CartResponse  # includes total, ETA and problems
    delivery_city: str
    delivery_address: str  # from the profile; empty if the profile has none
    budget_warning: str | None  # only a warning: the order is still possible
    needs_second_confirmation: bool  # True above Rs 2,000
    confirmation_id: str | None  # None when the cart has problems: there is nothing safe to confirm
    expires_at: datetime | None


class PlaceOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")  # so sending an address is an error, not silently ignored

    confirmation_id: str


OrderId = Annotated[int, Field(ge=1, le=2_147_483_647, description="The id from place_order.")]
OrderStatus = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]


class OrderLine(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dish_id: str
    name: str
    unit_price: int
    quantity: int


class OrderOut(BaseModel):
    id: int
    status: OrderStatus
    restaurant_name: str
    items: list[OrderLine]
    total: int
    delivery_city: str
    delivery_address: str
    placed_at: datetime
    eta_minutes: int  # promised when the order was placed
    minutes_left: int  # until delivery; 0 once delivered or cancelled
    can_cancel: bool


class OrderList(BaseModel):
    orders: list[OrderOut]  # the newest first


class OrderAgainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    replace_cart: bool = False


class OrderAgainResponse(BaseModel):
    added: bool  # False: nothing has changed, because the cart is not empty. message says what to do.
    message: str
    changes: list[str]  # what is different from the old order: new prices, and dishes that cannot be added, with the reason
    cart: CartResponse


class PlaceOrderResponse(BaseModel):
    placed: bool  # False: nothing was ordered, a second confirmation is needed
    message: str
    confirmation_id: str | None  # the second id, only when placed is False
    expires_at: datetime | None
    order: OrderOut | None
