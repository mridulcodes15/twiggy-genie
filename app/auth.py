"""Passwords and bearer tokens. The MCP server will reuse user_from_token()."""
import hashlib
import secrets

import bcrypt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import clock
from .db import get_db
from .models import ApiToken, User

TOKEN_LIFETIME_SECONDS = 90 * 24 * 60 * 60

bearer = HTTPBearer(auto_error=False)

# Checked when an email does not exist, so a wrong email takes as long as a wrong password.
_DUMMY_HASH = bcrypt.hashpw(b"dummy-password", bcrypt.gensalt()).decode()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def password_matches(password: str, password_hash: str | None) -> bool:
    ok = bcrypt.checkpw(password.encode(), (password_hash or _DUMMY_HASH).encode())
    return ok and password_hash is not None


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_token(db: Session, user: User, lifetime_seconds: int = TOKEN_LIFETIME_SECONDS) -> str:
    """Make a random token, save its hash, and return the token itself (shown only once)."""
    token = secrets.token_urlsafe(32)
    db.add(ApiToken(
        token_hash=_hash_token(token),
        user_id=user.id,
        expires_at=clock.now() + lifetime_seconds,
    ))
    db.commit()
    return token


def user_from_token(db: Session, token: str) -> User | None:
    row = db.get(ApiToken, _hash_token(token))
    if row is None or row.expires_at <= clock.now():
        return None
    return db.get(User, row.user_id)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    """Add this as a dependency and the route only runs for a logged-in user."""
    user = user_from_token(db, credentials.credentials) if credentials else None
    if user is None:
        raise HTTPException(401, "Missing or invalid token", headers={"WWW-Authenticate": "Bearer"})
    return user
