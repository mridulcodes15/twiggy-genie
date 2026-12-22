"""Shapes of the JSON going in and out. Pydantic rejects anything that does not fit."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .models import AllergenTag, VegType

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]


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


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)

    @field_validator("password")
    @classmethod
    def fits_bcrypt(cls, value: str) -> str:
        if len(value.encode()) > 72:
            raise ValueError("password is too long (72 bytes max)")
        return value


class SignupRequest(Credentials, Profile):
    pass


class TokenResponse(BaseModel):
    token: str


class ProfileResponse(Profile):
    model_config = ConfigDict(from_attributes=True)  # can be built from a User row

    id: int
    email: str | None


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


class SearchFilters(BaseModel):
    cuisine: str | None = Field(default=None, description="For example 'Chinese'. Upper/lower case does not matter.")
    veg: bool = Field(default=False, description="True: only count vegetarian dishes.")
    max_price: int | None = Field(default=None, gt=0, description="Highest price of one dish, in rupees.")
    min_rating: float | None = Field(default=None, ge=0, le=5, description="Lowest restaurant rating.")
    max_eta_minutes: int | None = Field(default=None, gt=0, description="Longest delivery time, prep + travel.")


class SearchResult(RestaurantOut):
    matching_dishes: int  # dishes that fit the filters AND are safe for this user
    price_from: int  # cheapest matching dish
    eta_minutes: int  # quickest matching dish + travel


class SearchResponse(BaseModel):
    restaurants: list[SearchResult]
    note: str | None = None  # says why the list is empty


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


# ---------- Cart ----------

MAX_QUANTITY = 50  # of one dish in one cart: enough for an office, stops typos like 1000


class AddToCart(BaseModel):
    dish_id: str  # never a name: one restaurant can have several dishes with the same name
    quantity: int = Field(default=1, ge=1, le=MAX_QUANTITY)


class ChangeQuantity(BaseModel):
    quantity: int = Field(ge=1, le=MAX_QUANTITY)


class CartLine(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int
    line_total: int


class CartResponse(BaseModel):
    restaurant: RestaurantOut | None  # None when the cart is empty
    items: list[CartLine]
    total: int
    eta_minutes: int | None
    problems: list[str]  # anything here means this cart cannot be ordered as it is
