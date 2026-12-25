"""Every test run gets its own empty database.

pytest              a temporary SQLite file: fast, and needs no internet
pytest --postgres   a temporary schema inside TEST_DATABASE_URL, deleted at the end
"""
import os
import secrets
import tempfile

import pytest
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema


def pytest_addoption(parser):
    parser.addoption("--postgres", action="store_true", help="run on TEST_DATABASE_URL instead of SQLite")


def pytest_configure(config):
    """Runs before any test file is read, so the settings are right when the app is imported."""
    os.environ["SIMULATOR_SPEED"] = "1"
    os.environ["GROQ_API_KEY"] = os.environ["GEMINI_API_KEY"] = ""  # no test may ever call a real model
    os.environ["GENIE_FAKE_MODEL"] = ""
    os.environ["ALLOWED_ORIGINS"] = "https://genie.example"
    if config.getoption("--postgres"):
        os.environ["DATABASE_URL"] = _make_postgres_schema(config)
    else:
        config.test_folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        os.environ["DATABASE_URL"] = f"sqlite:///{config.test_folder.name}/test.db"

    # If the app was imported too early it would still hold the real DATABASE_URL. Never test on that.
    from app.db import DATABASE_URL
    if DATABASE_URL != os.environ["DATABASE_URL"]:
        raise pytest.UsageError("The app is not using the test database. Stopping.")


def _make_postgres_schema(config) -> str:
    load_dotenv()
    if not os.getenv("TEST_DATABASE_URL"):
        raise pytest.UsageError("--postgres needs TEST_DATABASE_URL in .env")
    url = make_url(os.environ["TEST_DATABASE_URL"]).set(drivername="postgresql+psycopg")
    config.admin_engine = create_engine(url)
    config.test_schema = "test_" + secrets.token_hex(6)
    with config.admin_engine.begin() as connection:
        connection.execute(CreateSchema(config.test_schema))
    # search_path makes Postgres create and look for every table inside our schema.
    url = url.update_query_dict({"options": f"-csearch_path={config.test_schema}"})
    return url.render_as_string(hide_password=False)


def pytest_unconfigure(config):
    """Runs at the end, also when tests failed."""
    if hasattr(config, "test_schema"):
        with config.admin_engine.begin() as connection:
            connection.execute(DropSchema(config.test_schema, cascade=True))
    if hasattr(config, "test_folder"):
        from app.db import engine
        engine.dispose()  # Windows cannot delete a file that is open, so every run used to leave its database behind
        config.test_folder.cleanup()


@pytest.fixture(scope="session")
def database():
    """The tables and the restaurants. The app itself never creates them."""
    from app.seed import prepare_database
    prepare_database()


@pytest.fixture(scope="session")  # start the app once for the whole run; every test makes its own user
def client(database):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def fresh_token_limit():
    """Every test makes users, all from one address. Together they must never reach the limits."""
    from app.main import email_checks_per_ip, eval_tokens_per_ip
    eval_tokens_per_ip.reset()
    email_checks_per_ip.reset()


@pytest.fixture
def login(client):
    """login(diet="veg", ...) makes a new user and returns the headers to act as them."""
    def _login(diet="nonveg", allergens=(), city="Bengaluru", budget=500):
        profile = {"diet": diet, "allergens": list(allergens), "city": city, "budget": budget}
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
