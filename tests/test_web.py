"""Settings, health checks and calls from web pages on other domains."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import get_db
from app.settings import database_url, split_list


@pytest.mark.parametrize("given, expected", [
    ("postgres://u:p@host/db?sslmode=require", "postgresql+psycopg://u:p@host/db?sslmode=require"),
    ("postgresql://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
    ("postgresql+psycopg://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
    ("sqlite:///./twiggy.db", "sqlite:///./twiggy.db"),
])
def test_database_url_forms(given, expected):
    assert database_url(given) == expected


def test_split_list():
    assert split_list("https://a.com/, https://b.com,") == ["https://a.com", "https://b.com"]
    assert split_list("") == []


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/db").json() == {"status": "ok"}


def preflight(client, path, origin):
    """The question a browser asks before it sends the real request."""
    return client.options(path, headers={
        "Origin": origin, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type,mcp-protocol-version"})


@pytest.mark.parametrize("path", ["/api/cart/items", "/mcp"])
def test_known_web_apps_may_call(client, path):
    for origin in ("https://genie.example", "http://localhost:3000", "http://127.0.0.1:6274"):
        answer = preflight(client, path, origin)
        assert answer.status_code == 200
        assert answer.headers["access-control-allow-origin"] == origin
        assert "authorization" in answer.headers["access-control-allow-headers"]


@pytest.mark.parametrize("origin", [
    "https://evil.example", "https://genie.example.evil.com", "http://localhost.evil.com", "http://localhost:3000.evil.com"])
def test_other_web_apps_may_not(client, origin):
    for path in ("/api/cart/items", "/mcp"):
        assert "access-control-allow-origin" not in preflight(client, path, origin).headers


def test_an_error_can_still_be_read_by_the_web_app(client):
    answer = client.post("/mcp", json={}, headers={"Origin": "https://genie.example"})
    assert answer.status_code == 401
    assert answer.headers["access-control-allow-origin"] == "https://genie.example"


def test_health_db_hides_the_reason_when_the_database_is_down(client):
    broken = create_engine("postgresql+psycopg://secret-user:secret-password@127.0.0.1:1/x")

    def broken_db():
        with Session(broken) as db:
            yield db

    client.app.dependency_overrides[get_db] = broken_db
    try:
        answer = client.get("/health/db")
    finally:
        client.app.dependency_overrides.clear()
    assert answer.status_code == 503
    assert "secret" not in answer.text
    assert client.get("/health").status_code == 200
