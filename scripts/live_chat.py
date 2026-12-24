"""One real conversation with the live model, so you can watch Genie work.

    python scripts/live_chat.py
    python scripts/live_chat.py "chicken biryani for two" "yes"
    python scripts/live_chat.py --jain "something spicy" "no"

Needs GROQ_API_KEY or GEMINI_API_KEY in .env. It uses its own throwaway database, so nothing in twiggy.db or
Postgres changes. Each run uses up some of the free daily quota.
"""
import atexit
import json
import logging
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))  # so that "app" is found
sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles do not always know ₹
folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = f"sqlite:///{folder.name}/live.db"  # before the app reads its settings

from fastapi.testclient import TestClient  # noqa: E402

from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import prepare_database  # noqa: E402

atexit.register(engine.dispose)  # Windows cannot delete a file that is open, so close it before the folder is deleted

PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500, "address": "12 Test Street"}
if "--jain" in sys.argv:
    sys.argv.remove("--jain")
    PROFILE |= {"diet": "jain", "allergens": [], "city": "Pune"}
MESSAGES = sys.argv[1:] or ["Something spicy under ₹400", "Swap it for something less spicy", "yes"]


def show(event: str, data: dict) -> None:
    if event == "text":
        print(data["text"], end="")
    elif event == "tool_end":
        print(f"\n   [{data['tool']}] {json.dumps(data['details']['input'], ensure_ascii=False)} -> {data['summary']}")
    elif event == "preview":
        lines = ", ".join(f"{i['quantity']} x {i['name']}" for i in data["cart"]["items"])
        print(f"   [PREVIEW] {lines} = ₹{data['cart']['total']}, limit {data['max_total']}")
    elif event == "order":
        print(f"   [ORDER {data['id']}] {data['status']}, ₹{data['total']}, to {data['delivery_address']}")
    elif event == "text_reset":
        print("\n   [forget the text above, a new answer starts]")
    elif event == "error":
        print(f"\n   [ERROR] {data['message']}")


class PrintAttempts(logging.Handler):
    """Shows every model that was asked or skipped. Only here: in the app these lines stay in the server log."""
    def emit(self, record):
        attempts.append(f"      {record.getMessage()}")


attempts: list[str] = []
genie_log = logging.getLogger("genie")
genie_log.addHandler(PrintAttempts())
genie_log.setLevel(logging.INFO)
genie_log.propagate = False
logging.getLogger("httpx2").setLevel(logging.WARNING)
logging.getLogger("mcp").setLevel(logging.WARNING)
prepare_database()
with TestClient(app) as client:
    token = client.post("/api/eval/token", json=PROFILE).json()["token"]
    for message in MESSAGES:
        print(f"\n\nYOU: {message}\nGENIE: ", end="")
        started = time.monotonic()
        answer = client.post("/api/chat", headers={"Authorization": f"Bearer {token}"},
                             json={"message": message, "conversation_id": "live-conversation"})
        if answer.status_code != 200:
            sys.exit(f"{answer.status_code}: {answer.json()['detail']}")
        for block in answer.text.strip().split("\n\n"):
            name, data = block.split("\n")
            data = json.loads(data.removeprefix("data: "))
            show(name.removeprefix("event: "), data)
        print(f"\n   ({time.monotonic() - started:.1f} s, {data['tool_calls']} tools, {data['input_tokens']} + "
              f"{data['output_tokens']} tokens)")
        print("   models:", *(attempts or ["      none needed"]), sep="\n")
        attempts.clear()
