"""Demo users: a ready-made profile, for one day, without signing up.

A demo user is an ordinary user with `demo_since` filled in. No shop code asks whether somebody is a demo
user, so the demo shows exactly the real app.
"""
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import clock
from .auth import create_token
from .db import get_db
from .limits import RateLimit, client_ip
from .models import ApiToken, CartItem, ChatUsage, Confirmation, Order, OrderItem, StoredConversation, User
from .schemas import DemoRequest, DemoSession, PresetId, Profile

DEMO_SECONDS = 24 * 60 * 60

# The web app shows the same three in frontend/src/lib/demo.ts.
PRESETS: dict[PresetId, Profile] = {
    "veg-mumbai": Profile(diet="veg", allergens=["peanut"], city="Mumbai", budget=500,
                          address="Demo address, Bandra West"),
    "jain-pune": Profile(diet="jain", city="Pune", budget=400, address="Demo address, Kothrud"),
    "nonveg-hyderabad": Profile(diet="nonveg", city="Hyderabad", budget=600, address="Demo address, Banjara Hills"),
}

sessions_per_ip = RateLimit(calls=20, seconds=60 * 60)  # enough for an office that shares one address


def delete_old_demo_users(db: Session) -> None:
    """Delete demo users older than 24 hours with everything they own.

    demo_since is NULL for everybody else, and in SQL `NULL < number` is never true, so a real user or a
    test user from /api/eval/token can never be in this list.
    """
    old_users = db.scalars(
        select(User.id)
        .where(User.demo_since.is_not(None), User.demo_since < clock.now() - DEMO_SECONDS)
        .with_for_update(skip_locked=True)  # Postgres: two cleanups at once share the work instead of colliding
    ).all()
    if not old_users:
        return
    # Children first, because rows that point at a user stop that user from being deleted.
    their_orders = select(Order.id).where(Order.user_id.in_(old_users))
    db.execute(delete(OrderItem).where(OrderItem.order_id.in_(their_orders)))
    for table in (Order, CartItem, Confirmation, ApiToken, StoredConversation, ChatUsage):
        db.execute(delete(table).where(table.user_id.in_(old_users)))
    db.execute(delete(User).where(User.id.in_(old_users)))
    db.commit()


router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.post("/session", response_model=DemoSession, status_code=201)
def start_demo(body: DemoRequest, request: Request, db: Session = Depends(get_db)):
    if not sessions_per_ip.allow(client_ip(request)):
        raise HTTPException(429, "That's a lot of demos from one place. Please try again in an hour, "
                                 "or create a free account.", headers={"Retry-After": "3600"})
    delete_old_demo_users(db)
    user = User(**PRESETS[body.preset].model_dump(), demo_since=clock.now())
    db.add(user)
    db.commit()
    token = create_token(db, user, DEMO_SECONDS)
    return DemoSession(token=token, expires_at=datetime.fromtimestamp(user.demo_since + DEMO_SECONDS, UTC))
