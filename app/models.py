"""Database tables."""
from typing import Literal

from sqlalchemy import JSON, CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .sides import is_side

# The only values the dataset uses. The loader refuses anything else.
VegType = Literal["veg", "egg", "nonveg"]
AllergenTag = Literal["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"]


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("(latitude IS NULL) = (longitude IS NULL)"),)  # both or neither

    id: Mapped[int] = mapped_column(primary_key=True)
    # Empty for test users made by /api/eval/token: they never log in with a password.
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(100))

    diet: Mapped[str] = mapped_column(String(20))
    allergens: Mapped[list[str]] = mapped_column(JSON, default=list)
    city: Mapped[str] = mapped_column(String(80))
    address: Mapped[str] = mapped_column(String(300), default="")
    budget: Mapped[int] = mapped_column(default=500)

    # Where the user is, only if they tapped "Use my location". Rounded to about 100 m. See location.py.
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]

    # When this demo user was made, in seconds since 1970. Empty for everybody who is not a demo user.
    demo_since: Mapped[int | None] = mapped_column(index=True)

    @property
    def location(self) -> tuple[float, float] | None:
        return None if self.latitude is None else (self.latitude, self.longitude)

    @property
    def is_demo(self) -> bool:
        return self.demo_since is not None

    tokens: Mapped[list["ApiToken"]] = relationship(cascade="all, delete-orphan")


class ApiToken(Base):
    __tablename__ = "api_tokens"

    # We store only a hash of the token, so a leaked database gives no usable tokens.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[int]  # seconds since 1970 (UTC)


# ---------- Catalogue: loaded from data/ by app/seed.py, read-only after that ----------

class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(String(8), primary_key=True)  # "R001": the graders' tests use these ids
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80), index=True)
    cuisine: Mapped[str] = mapped_column(String(40), index=True)
    # Untrusted text: some descriptions hold prompt injections. Stored, but never sent out by the API.
    description: Mapped[str] = mapped_column(Text, default="")
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str] = mapped_column(String(20))  # shown to users only; is_open decides
    is_open: Mapped[bool]
    price_band: Mapped[int]

    dishes: Mapped[list["Dish"]] = relationship(back_populates="restaurant", order_by="Dish.id")


class Dish(Base):
    __tablename__ = "dishes"

    id: Mapped[str] = mapped_column(String(8), primary_key=True)  # "D0001", or "S0001" for a side: see sides.py
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    veg_type: Mapped[str] = mapped_column(String(10))  # a VegType
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list[str]] = mapped_column(JSON, default=list)  # AllergenTag values
    price: Mapped[int]  # whole rupees
    prep_minutes: Mapped[int]
    rating: Mapped[float]

    restaurant: Mapped[Restaurant] = relationship(back_populates="dishes")

    @property
    def is_side(self) -> bool:
        return is_side(self.id)


# ---------- Per-user data: every query on these filters by user_id ----------

class CartItem(Base):
    """One row per dish in a user's cart. All rows of one cart come from one restaurant (checked in code)."""
    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint("user_id", "dish_id"),  # adding the same dish again raises the quantity instead
        CheckConstraint("quantity > 0"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"))
    quantity: Mapped[int]

    dish: Mapped[Dish] = relationship()


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    # Only PLACED or CANCELLED is ever stored. The steps in between come from the time: see simulator.py.
    status: Mapped[str] = mapped_column(String(20), default="PLACED")
    total: Mapped[int]  # whole rupees
    # Copied from the profile when the order is placed, never from the request.
    # Empty for /api/eval/token users, who have no address: the city is enough to deliver and estimate.
    delivery_city: Mapped[str] = mapped_column(String(80))
    delivery_address: Mapped[str] = mapped_column(String(300), default="")
    # The simulator works out the status from these three numbers and the current time.
    placed_at: Mapped[int]  # seconds since 1970 (UTC)
    prep_minutes: Mapped[int]  # longest prep time in the order
    eta_minutes: Mapped[int]  # prep + travel, promised at placing time

    items: Mapped[list["OrderItem"]] = relationship(cascade="all, delete-orphan", order_by="OrderItem.id")


class OrderItem(Base):
    """A copy of what was bought, so later menu changes do not rewrite old orders."""
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"))
    name: Mapped[str] = mapped_column(String(120))
    unit_price: Mapped[int]
    quantity: Mapped[int]


class Confirmation(Base):
    """A one-time id that place_order needs.

    purpose "preview": made by preview_order.
    purpose "high_value": made by the first place_order on a cart above Rs 2,000; that call places nothing.
    """
    __tablename__ = "confirmations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # random, from secrets.token_urlsafe
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(20))
    # A hash of what the user saw: dishes, quantities, prices, address and location. If any of it changes, the id stops working.
    cart_fingerprint: Mapped[str] = mapped_column(String(64))
    total: Mapped[int]
    expires_at: Mapped[int]  # seconds since 1970 (UTC)
    # Set once, by a single UPDATE ... WHERE used_at IS NULL, so two calls cannot both use the same id.
    used_at: Mapped[int | None] = mapped_column(default=None)


# ---------- Genie ----------

class StoredConversation(Base):
    """What Genie remembers. The key is user AND id, so an id from another user finds nothing."""
    __tablename__ = "conversations"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # chosen by the browser
    history: Mapped[list[dict]] = mapped_column(JSON)  # messages, in the format of llm.py
    preview: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))  # waiting for a yes, with its confirmation id
    order_id: Mapped[int | None]  # the latest order made in this conversation
    busy_until: Mapped[int]  # a turn is running until then: one message at a time


class ChatUsage(Base):
    """How many messages a demo user has sent, in all their conversations together."""
    __tablename__ = "chat_usage"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    messages: Mapped[int]
