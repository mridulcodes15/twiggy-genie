"""Twiggy Commerce API."""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from . import cart, catalogue, chat, demo, location, orders, past_orders, profile, restrictions, suggestions
from .auth import create_token, current_user, hash_password, password_matches
from .db import get_db
from .eta import find_city
from .limits import RateLimit, client_ip
from .mcp_server import mcp, mcp_app
from .models import Dish, User
from .schemas import Credentials, NewEmail, Profile, ProfileResponse, SignupRequest, TokenResponse
from .settings import ALLOWED_ORIGINS, ON_A_HOST


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs for every new copy of the app, so it must be quick and must not touch the database: see seed.py."""
    async with mcp.session_manager.run():  # a mounted app's own startup is not run for us
        yield


app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)
app.include_router(catalogue.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(past_orders.router)
app.include_router(demo.router)
app.include_router(location.router)
app.include_router(profile.router)
app.include_router(restrictions.router)
app.include_router(suggestions.router)
app.include_router(chat.router)

# A browser asks us first whether a page from another domain may call us (CORS).
# Cookies stay off: we identify people by bearer token only.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=None if ON_A_HOST else r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id", "WWW-Authenticate"],
)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError):
    """FastAPI's own 422 answer repeats the bad value. NaN cannot be written as JSON, so that would crash."""
    try:
        return await request_validation_exception_handler(request, error)
    except ValueError:
        return JSONResponse({"detail": "A number in the request is not a real number"}, status_code=422)


@app.get("/health")
def health():
    """Is the server up? Does not touch the database, so frequent checks let Neon go to sleep."""
    return {"status": "ok"}


@app.get("/health/db")
def health_db(db: Session = Depends(get_db)):
    """Can we read a dish of the dataset? Sides alone are no menu, and without them the app works too. The exact reason stays out of the answer: it can contain the database's address."""
    try:
        dish = db.scalar(select(Dish.id).where(Dish.id.startswith("D")).limit(1))
    except SQLAlchemyError:
        raise HTTPException(503, "The database is not reachable, or its tables are missing")
    if dish is None:
        raise HTTPException(503, "The database has no dishes yet")
    return {"status": "ok"}


# Both answers below tell whether an email has an account, so together they count for one limit. Otherwise somebody could
# find out with a long list of emails. A sign-up in the web page needs two calls, so this is 20 new users per hour.
email_checks_per_ip = RateLimit(calls=40, seconds=60 * 60)
EMAIL_TAKEN = "That email is already registered"


def limit_email_checks(request: Request) -> None:
    if not email_checks_per_ip.allow(client_ip(request)):
        raise HTTPException(429, "That's a lot of sign-ups from one place. Please try again in an hour, or try the demo.",
                            headers={"Retry-After": "3600"})


@app.post("/api/signup/check", dependencies=[Depends(limit_email_checks)], status_code=204)
def check_email(body: NewEmail, db: Session = Depends(get_db)):
    """Is this email still free? For the first step of the sign-up, so that nobody answers two questions for nothing."""
    if db.scalar(select(User.id).where(User.email == body.email.lower())):
        raise HTTPException(409, EMAIL_TAKEN)


@app.post("/api/signup", response_model=TokenResponse, dependencies=[Depends(limit_email_checks)], status_code=201)
def signup(body: SignupRequest, db: Session = Depends(get_db)):
    user = User(
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        **profile.first_profile(body),
    )
    db.add(user)
    try:
        db.commit()  # the unique constraint on email catches duplicates, even concurrent ones
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, EMAIL_TAKEN)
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
    if find_city(body.city) != find_city(user.city):  # a location in the old city says nothing about the new one
        user.latitude = user.longitude = None
    for field, value in body.model_dump().items():
        setattr(user, field, value)
    db.commit()
    return user


# Graders make a new user for every test, so this must never be in their way. It only stops a runaway script.
eval_tokens_per_ip = RateLimit(calls=1000, seconds=60 * 60)


@app.post("/api/eval/token", response_model=TokenResponse)
def eval_token(body: Profile, request: Request, db: Session = Depends(get_db)):
    """Required by the brief: a fresh user with this profile, and a token for it."""
    if not eval_tokens_per_ip.allow(client_ip(request)):
        raise HTTPException(429, "At most 1,000 test tokens per hour from one address. A token works for 90 days, "
                                 "so you can use one again.", headers={"Retry-After": "3600"})
    user = User(**body.model_dump())
    db.add(user)
    db.commit()
    return TokenResponse(token=create_token(db, user))


# Last, because "/" matches every address the routes above did not.
app.mount("/", mcp_app)
