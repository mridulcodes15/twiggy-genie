"""Every setting comes from an environment variable. This is the only file that reads them.

On a laptop they can live in .env. A real environment variable wins over .env.
`or` is used for the defaults so that an empty value, as in .env.example, counts as not set.
"""
import os

from dotenv import load_dotenv

load_dotenv()


def database_url(url: str) -> str:
    """Hosts write postgres:// or postgresql://. SQLAlchemy also needs the driver's name in there."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


def split_list(text: str) -> list[str]:
    """'https://a.com/, https://b.com' -> ['https://a.com', 'https://b.com']"""
    return [item.strip().rstrip("/") for item in text.split(",") if item.strip()]


DATABASE_URL = database_url(os.getenv("DATABASE_URL") or "sqlite:///./twiggy.db")

# Web apps on other domains that may call us. Pages on localhost always may.
ALLOWED_ORIGINS = split_list(os.getenv("ALLOWED_ORIGINS") or "")

# How many proxies stand between the internet and this app. Needed to read a caller's real address: see limits.py.
PROXY_COUNT = int(os.getenv("PROXY_COUNT") or "1")

# 1 = real time. 60 = one real second counts as one minute, for demos.
SIMULATOR_SPEED = float(os.getenv("SIMULATOR_SPEED") or "1")
