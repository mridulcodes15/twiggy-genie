import os
import tempfile

import pytest

# Point the app at a throwaway database BEFORE it is imported.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def login(client):
    """login(diet="veg", ...) makes a new user and returns the headers to act as them."""
    def _login(diet="nonveg", allergens=(), city="Bengaluru"):
        profile = {"diet": diet, "allergens": list(allergens), "city": city}
        token = client.post("/api/eval/token", json=profile).json()["token"]
        return {"Authorization": f"Bearer {token}"}
    return _login
