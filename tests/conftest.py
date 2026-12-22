import os
import tempfile

import pytest

# Point the app at a throwaway database BEFORE it is imported.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")  # start the app once for the whole run; every test makes its own user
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


@pytest.fixture
def clock(monkeypatch):
    """Stops time. clock.forward(60) jumps one minute ahead."""
    class FakeClock:
        time = 1_800_000_000

        def forward(self, seconds):
            self.time += seconds

    fake = FakeClock()
    monkeypatch.setattr("app.clock.now", lambda: fake.time)
    return fake


@pytest.fixture
def shop(client):
    """Short names for the steps of an order, so the tests read like a story."""
    class Shop:
        def add(self, headers, dish_id="D0001", quantity=1):
            response = client.post("/api/cart/items", headers=headers,
                                   json={"dish_id": dish_id, "quantity": quantity})
            assert response.status_code == 200, response.text

        def cart(self, headers):
            return client.get("/api/cart", headers=headers).json()

        def preview_id(self, headers):
            return client.post("/api/orders/preview", headers=headers, json={}).json()["confirmation_id"]

        def place(self, headers, confirmation_id, **extra):
            return client.post("/api/orders", headers=headers, json={"confirmation_id": confirmation_id, **extra})

        def order(self, headers, dish_id="D0001"):
            """Do all of the above and return the new order."""
            self.add(headers, dish_id)
            return self.place(headers, self.preview_id(headers)).json()["order"]

        def track(self, headers, order_id):
            return client.get(f"/api/orders/{order_id}", headers=headers)

        def cancel(self, headers, order_id):
            return client.post(f"/api/orders/{order_id}/cancel", headers=headers)

    return Shop()
