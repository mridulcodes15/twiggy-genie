"""Twiggy Commerce API."""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import cart, catalogue, orders
from .auth import create_token, current_user, hash_password, password_matches
from .db import Base, SessionLocal, engine, get_db
from .mcp_server import mcp, mcp_app
from .models import User
from .schemas import Credentials, Profile, ProfileResponse, SignupRequest, TokenResponse
from .seed import load_catalogue


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)  # create any missing tables at startup
    with SessionLocal() as db:
        load_catalogue(db)  # restaurants and dishes from data/, only on the first start
    async with mcp.session_manager.run():  # a mounted app's own startup is not run for us
        yield


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
app.include_router(catalogue.router)
app.include_router(cart.router)
app.include_router(orders.router)


@app.post("/api/signup", response_model=TokenResponse, status_code=201)
def signup(body: SignupRequest, db: Session = Depends(get_db)):
    user = User(
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        **body.model_dump(exclude={"email", "password"}),
    )
    db.add(user)
    try:
        db.commit()  # the unique constraint on email catches duplicates, even concurrent ones
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That email is already registered")
    return TokenResponse(token=create_token(db, user))


@app.post("/api/login", response_model=TokenResponse)
def login(body: Credentials, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not password_matches(body.password, user.password_hash if user else None):
        raise HTTPException(401, "Wrong email or password")
    return TokenResponse(token=create_token(db, user))


@app.get("/api/me", response_model=ProfileResponse)
def read_profile(user: User = Depends(current_user)):
    return user


@app.put("/api/me", response_model=ProfileResponse)
def update_profile(body: Profile, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user = db.merge(user)
    for field, value in body.model_dump().items():
        setattr(user, field, value)
    db.commit()
    return user


@app.post("/api/eval/token", response_model=TokenResponse)
def eval_token(body: Profile, db: Session = Depends(get_db)):
    """Required by the brief: a fresh user with this profile, and a token for it."""
    user = User(**body.model_dump())
    db.add(user)
    db.commit()
    return TokenResponse(token=create_token(db, user))


# Last, because "/" matches every address the routes above did not.
app.mount("/", mcp_app)
