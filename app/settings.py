"""Every setting comes from an environment variable. This is the only file that reads them.

On a laptop they can live in .env. A real environment variable wins over .env.
`or` is used for the defaults so that an empty value, as in .env.example, counts as not set.
"""
import logging
import os
from collections.abc import Mapping

from dotenv import load_dotenv

load_dotenv()

# The log shows warnings of all libraries, and everything from Genie: which model was asked, and how it went.
# It is set up here because this file is read before anything can go wrong.
logging.basicConfig(format="%(levelname)s: %(name)s: %(message)s")
logging.getLogger("genie").setLevel(logging.INFO)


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

# Hosts set these by themselves. PORT is the general one: many hosts tell the app its port like that. Vercel's runtime
# always sets VERCEL_IPC_PATH; it sets VERCEL only if the project shows its "system environment variables".
HOST_SIGNS = ("PORT", "RENDER", "RAILWAY_ENVIRONMENT", "FLY_APP_NAME", "K_SERVICE", "DYNO", "VERCEL", "VERCEL_ENV",
              "VERCEL_IPC_PATH", "AWS_LAMBDA_FUNCTION_NAME", "WEBSITE_SITE_NAME", "KUBERNETES_SERVICE_HOST")


def host_signs(environment: Mapping[str, str]) -> list[str]:
    """Why this looks like a real server. An empty list means: somebody's own computer."""
    signs = [f"{name} is set" for name in HOST_SIGNS if environment.get(name)]
    if environment.get("APP_ENV", "").lower() == "production":
        signs.append("APP_ENV is production")
    return signs


ON_A_HOST = bool(host_signs(os.environ))

# Web apps on other domains that may call us. Pages on localhost may too, but only while the app itself runs there.
ALLOWED_ORIGINS = split_list(os.getenv("ALLOWED_ORIGINS") or "")

# How many proxies stand between the internet and this app. Needed to read a caller's real address: see limits.py.
PROXY_COUNT = int(os.getenv("PROXY_COUNT") or "1")

# The language models, tried in this order. Without a key, that provider is skipped.
GROQ_API_KEY = os.getenv("GROQ_API_KEY") or ""
GROQ_MODEL = os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"
# Asked last. Groq counts every model separately, so it still answers when the first one is used up for today.
GROQ_SPARE_MODEL = os.getenv("GROQ_SPARE_MODEL") or "openai/gpt-oss-20b"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or ""
GEMINI_MODEL = os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"

# 1 = practice mode, for your own computer only: see practice.py. Anything else is off.
FAKE_MODEL = os.getenv("GENIE_FAKE_MODEL") == "1"

# 1 = real time. 60 = one real second counts as one minute, for demos.
SIMULATOR_SPEED = float(os.getenv("SIMULATOR_SPEED") or "1")
