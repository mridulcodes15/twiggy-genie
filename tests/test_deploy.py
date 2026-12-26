"""What Vercel needs from us: no work at startup, the right files, few connections, and the seed command."""
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app.db import engine
from app.main import eval_tokens_per_ip
from app.settings import HOST_SIGNS, host_signs

ROOT = Path(__file__).parent.parent
VERCEL = json.loads((ROOT / "vercel.json").read_text())
FUNCTION = VERCEL["functions"]["app/main.py"]
PROFILE = {"diet": "veg", "city": "Pune"}
on_postgres = pytest.mark.skipif(engine.dialect.name != "postgresql", reason="needs pytest --postgres")


def run(*command, **environment):
    """Starts a real program in its own process, without the signs of a host."""
    clean = {key: value for key, value in os.environ.items() if key not in HOST_SIGNS}
    return subprocess.run([sys.executable, *command], cwd=ROOT, env=clean | environment, capture_output=True, text=True)


# ---------- The settings files ----------

def test_the_function_runs_in_singapore():
    assert VERCEL["regions"] == ["sin1"] and "regions" not in FUNCTION


def test_the_data_and_the_app_are_not_left_out():
    left_out = FUNCTION["excludeFiles"]
    assert left_out == "{frontend,tests,docs,scripts,evals}/**"  # so data/ and app/ are in
    assert (ROOT / "data" / "restaurants.json").exists() and (ROOT / "data" / "dishes.json").exists()


def test_a_chat_turn_fits_into_the_time_limit():
    from app.agent import MODEL_SECONDS
    from app.chat import BUSY_SECONDS
    assert MODEL_SECONDS < BUSY_SECONDS < FUNCTION["maxDuration"] <= 300  # 300 is the most on the free plan


def test_versions_are_pinned():
    assert (ROOT / ".python-version").read_text().strip() == "3.12"
    packages = [line for line in (ROOT / "requirements.txt").read_text().splitlines() if line and line[0] != "#"]
    assert all("==" in line for line in packages) and not any("pytest" in line for line in packages)


# ---------- Starting ----------

START = """
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as client:
    print(client.get("/health").status_code, client.get("/health/db").status_code)
    print("mcp", client.post("/mcp", json={}).status_code)
"""


def test_starting_creates_and_loads_nothing(tmp_path):
    result = run("-c", START, DATABASE_URL=f"sqlite:///{tmp_path}/empty.db")
    assert result.stdout.split() == ["200", "503", "mcp", "401"], result.stderr
    with create_engine(f"sqlite:///{tmp_path}/empty.db").connect() as db:
        assert db.scalar(text("SELECT count(*) FROM sqlite_master")) == 0


def test_health_answers_without_a_database():
    result = run("-c", START, DATABASE_URL="postgresql://someone:secret@127.0.0.1:1/x")
    assert result.stdout.split()[:2] == ["200", "503"], result.stderr
    assert "secret" not in result.stdout + result.stderr


# ---------- The seed command ----------

COUNTS = "restaurants: 120\ndishes: 3000\nsides: 345\n"


def test_seeding_twice_gives_the_same(tmp_path):
    for _ in range(2):
        assert run("-m", "app.seed", DATABASE_URL=f"sqlite:///{tmp_path}/new.db").stdout == COUNTS


def test_seeding_notices_tables_from_an_older_version(tmp_path):
    address = f"sqlite:///{tmp_path}/old.db"
    with create_engine(address).begin() as db:
        db.execute(text("CREATE TABLE dishes (id VARCHAR(5) PRIMARY KEY)"))
    result = run("-m", "app.seed", DATABASE_URL=address)
    assert result.returncode != 0 and "dishes is from an older version" in result.stderr


@pytest.mark.parametrize("address, reason", [
    ("sqlite:///./never-made.db", "not set to a Postgres address"),
    ("postgresql://someone:secret@ep-x-pooler.example/db", "without -pooler"),
    ("postgresql://someone:secret@127.0.0.1:1/db", "The database refused"),
])
def test_the_seed_script_refuses_and_never_shows_the_address(address, reason):
    result = run("scripts/seed_production.py", DATABASE_URL=address)
    assert result.returncode != 0 and reason in result.stderr
    assert result.stdout == ""
    assert not any(part in result.stderr for part in ("secret", "someone", "127.0.0.1", "example"))
    assert not (ROOT / "never-made.db").exists()


@on_postgres
def test_the_seed_script_fills_an_empty_postgres_twice():
    """In a schema of its own, inside the test database."""
    schema = f"{engine.url.query['options'].removeprefix('-csearch_path=')}_seed"
    address = engine.url.update_query_dict({"options": f"-csearch_path={schema}"}).render_as_string(hide_password=False)
    with engine.begin() as db:
        db.execute(text(f"CREATE SCHEMA {schema}"))
    try:
        results = [run("scripts/seed_production.py", DATABASE_URL=address) for _ in range(2)]
        assert [r.stdout for r in results] == [COUNTS, COUNTS], results[0].stderr
        assert [r.stderr for r in results] == ["", ""]
    finally:
        with engine.begin() as db:
            db.execute(text(f"DROP SCHEMA {schema} CASCADE"))


# ---------- Database connections ----------

@on_postgres
def test_one_copy_uses_few_connections():
    pool = engine.pool
    assert pool.size() + pool._max_overflow == 5
    assert pool._recycle < 300  # Neon goes to sleep after 5 minutes


@on_postgres
def test_postgres_frees_the_lock_of_a_frozen_copy():
    with engine.connect() as db:
        assert db.scalar(text("SHOW idle_in_transaction_session_timeout")) == "30s"


def test_many_requests_of_one_user_at_once(client, login):
    """They all wait for the same lock with only a few connections. None may fail, and none may be lost."""
    me = login()
    add = {"dish_id": "D0001", "quantity": 1}
    with ThreadPoolExecutor(15) as pool:
        answers = list(pool.map(lambda _: client.post("/api/cart/items", headers=me, json=add), range(15)))
    assert [a.status_code for a in answers] == [200] * 15
    assert client.get("/api/cart", headers=me).json()["items"][0]["quantity"] == 15


# ---------- Test tokens ----------

def test_the_token_limit_is_generous_and_per_address(client, clock, monkeypatch):
    assert eval_tokens_per_ip.calls == 1000 and eval_tokens_per_ip.seconds == 3600
    monkeypatch.setattr(eval_tokens_per_ip, "calls", 3)  # so that the test is quick

    def ask(address):
        return client.post("/api/eval/token", json=PROFILE, headers={"X-Forwarded-For": address})

    assert [ask("1.1.1.1").status_code for _ in range(4)] == [200, 200, 200, 429]
    refused = ask("1.1.1.1")
    assert refused.headers["retry-after"] == "3600" and "1,000" in refused.json()["detail"]
    assert ask("2.2.2.2").status_code == 200
    clock.forward(3600)
    assert ask("1.1.1.1").status_code == 200


# ---------- Only the web app may call from a browser ----------

@pytest.mark.parametrize("name", HOST_SIGNS)
def test_every_host_sign_counts(name):
    assert host_signs({name: "1"}) and not host_signs({name: ""})


CORS = """
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as client:
    for origin in ("https://genie.example", "http://localhost:3000", "https://other.example"):
        answer = client.options("/api/chat", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
        print(answer.headers.get("access-control-allow-origin"))
"""


def test_on_a_host_only_the_web_app_may_call(tmp_path):
    result = run("-c", CORS, DATABASE_URL=f"sqlite:///{tmp_path}/x.db", VERCEL="1", ALLOWED_ORIGINS="https://genie.example/")
    assert result.stdout.split() == ["https://genie.example", "None", "None"], result.stderr


# ---------- The chat stream ----------

@pytest.fixture
def slow_turn(monkeypatch):
    """A turn that says one word, thinks for a second, and says another."""
    import asyncio

    from app import agent, llm

    async def turn(self, message, confidence=None):
        self.emit("text", {"text": "one"})
        await asyncio.sleep(1)
        self.emit("text", {"text": "two"})
        self.conversation.history.append({"role": "user", "content": message})

    monkeypatch.setattr(agent.Turn, "run", turn)
    monkeypatch.setattr(llm, "MODELS", [object()])


@pytest.fixture
def server(client):
    """The app on a real port. The test client collects a whole answer first, so it cannot show streaming."""
    import threading

    import uvicorn
    program = uvicorn.Server(uvicorn.Config(client.app, port=0, lifespan="off", log_level="warning"))
    thread = threading.Thread(target=program.run)
    thread.start()
    while not program.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{program.servers[0].sockets[0].getsockname()[1]}"
    program.should_exit = True
    thread.join()


def test_events_arrive_one_by_one(server, slow_turn, login):
    import httpx2
    arrived = {}
    with httpx2.stream("POST", f"{server}/api/chat", headers=login(),
                       json={"message": "hi", "conversation_id": "conversation-1"}) as answer:
        for line in answer.iter_lines():
            arrived[line] = time.monotonic()
        headers = answer.headers
    assert arrived['data: {"text": "two"}'] - arrived['data: {"text": "one"}'] > 0.8
    assert headers["content-type"].startswith("text/event-stream")
    assert headers["cache-control"] == "no-cache, no-transform" and headers["x-accel-buffering"] == "no"
    assert "content-length" not in headers and "content-encoding" not in headers


def test_a_closed_browser_does_not_end_the_request_early(client, slow_turn, login):
    """Vercel may freeze the app as soon as a request is over. So it may only be over when the turn is saved."""
    import asyncio

    from app.db import SessionLocal
    from app.main import app
    from app.models import StoredConversation

    body = json.dumps({"message": "hi", "conversation_id": "closed-browser"}).encode()
    headers = [(b"content-type", b"application/json"), (b"authorization", login()["Authorization"].encode())]
    scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1", "method": "POST",
             "scheme": "https", "path": "/api/chat", "raw_path": b"/api/chat", "query_string": b"", "root_path": "",
             "headers": headers, "client": ("5.5.5.5", 1), "server": ("genie", 443)}
    messages = [{"type": "http.request", "body": body, "more_body": False}]
    gone = asyncio.Event()

    async def receive():
        if messages:
            return messages.pop(0)
        await gone.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        if message.get("body"):
            gone.set()  # the browser closes after the first event

    asyncio.run(app(scope, receive, send))
    assert gone.is_set()
    with SessionLocal() as db:
        saved = db.query(StoredConversation).filter_by(id="closed-browser").order_by(StoredConversation.user_id.desc()).first()
    assert saved.busy_until == 0 and saved.history[-1]["content"] == "hi"
