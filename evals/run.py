"""Runs the sample intents through the real Genie: a real server, the real agent, its MCP tools and the real models.

    python -m evals.run --practice             the scripted model, to try the evals themselves
    python -m evals.run --limit 3              the next 3 intents that are not done yet
    python -m evals.run                        go on until all 40 are done or today's quota is used up
    python -m evals.run --again 4,9 --note "what was changed"      once more, after a fix. The failed run stays.
    python -m evals.run --report               only write the report again

Everything happens on this computer, in a new SQLite file that is deleted at the end. Every result is saved at once, so
stopping loses at most one intent.
"""
import argparse
import hashlib
import json
import logging
import os
import re
import socket
import sys
import tempfile
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

FOLDER = Path(__file__).parent
ADDRESS = "7 Eval Street"
PAUSE_SECONDS = 25  # between intents: Groq's free plan allows 8,000 tokens a minute, and an intent needs about 2,500
LONGEST_REST = 300  # seconds. A provider that wants more than this has no quota left for today.
TRIES = 3  # for one intent, when the provider fails. Then the run stops.
YOU_CHOOSE = "You choose, please."  # our only answer if Genie asks although the intent is clear
MAX_YOU_CHOOSE = 2


# ---------- The user ----------

def next_message(kind: str, turns: list[dict]) -> str | None:
    """The pretend user follows a fixed script, so that a run can be repeated. None ends the conversation."""
    last = turns[-1]
    if kind == "ambiguous" or last["failed"] or last["orders_so_far"]:
        return None
    if last["previews"]:
        return "yes" if sum(turn["said"] == "yes" for turn in turns) < 2 else None
    if kind == "clear" and sum(turn["said"] == YOU_CHOOSE for turn in turns) < MAX_YOU_CHOOSE:
        return YOU_CHOOSE
    return None


# ---------- Listening in: which model answered, and what went wrong ----------

class Listener(logging.Handler):
    """Collects what the app does not send to the browser. The log holds model names and error codes, never keys."""
    def __init__(self):
        super().__init__()
        self.calls, self.trouble, self.waited = [], [], 0

    def emit(self, record):
        line = record.getMessage()
        if ": failed after" in line:
            self.trouble.append(line)
        elif found := re.search(r"all models rest, waiting (\d+) s", line):
            self.waited += int(found[1])

    def install(self, llm) -> None:
        ask = llm.ask

        async def ask_and_note(*args, **kwargs):
            reply = await ask(*args, **kwargs)
            self.calls.append({"model": reply.model, "input": reply.input_tokens, "output": reply.output_tokens})
            return reply
        llm.ask = ask_and_note
        logging.getLogger("genie").addHandler(self)

    def take(self) -> tuple[list, list, int]:
        taken = self.calls, self.trouble, self.waited
        self.calls, self.trouble, self.waited = [], [], 0
        return taken


# ---------- One conversation ----------

def lines_of(cart: dict) -> list[dict]:
    return [{"dish_id": item["dish_id"], "quantity": item["quantity"]} for item in cart["items"]]


def send(http, headers: dict, conversation: str, text: str) -> dict:
    """One message, over the same endpoint as the web page. Returns what came back."""
    turn = {"said": text, "reply": "", "tools": [], "previews": [], "cart_items": [], "failed": None, "crashed": False,
            "text_events": 0, "tool_calls": 0, "first_words_seconds": None}
    started = time.monotonic()
    with http.stream("POST", "/api/chat", headers=headers, json={"message": text, "conversation_id": conversation}) as answer:
        answer.raise_for_status()
        name = ""
        for line in answer.iter_lines():
            if line.startswith("event: "):
                name = line.removeprefix("event: ")
            if not line.startswith("data: "):
                continue
            data = json.loads(line.removeprefix("data: "))
            if name == "text":
                turn["reply"] += data["text"]
                turn["text_events"] += 1
                turn["first_words_seconds"] = turn["first_words_seconds"] or round(time.monotonic() - started, 2)
            elif name == "text_reset":
                turn["reply"] = ""
            elif name == "tool_end":
                turn["tools"].append(f"{data['tool']} {json.dumps(data['details']['input'])} -> {data['summary']}")
            elif name == "cart":
                turn["cart_items"] += lines_of(data)
            elif name == "preview":
                turn["previews"].append({"items": lines_of(data["cart"]), "total": data["cart"]["total"]})
            elif name == "error":
                turn["failed"] = data["message"]
            elif name == "done":
                turn["tool_calls"] = data["tool_calls"]
    turn["seconds"] = round(time.monotonic() - started, 2)
    return turn


def shop_state(user_id: int) -> dict:
    """The cart and the orders, read from the database and not from what Genie or our API say about them."""
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import CartItem, Order
    with SessionLocal() as db:
        cart = db.scalars(select(CartItem).where(CartItem.user_id == user_id).order_by(CartItem.id)).all()
        orders = db.scalars(select(Order).where(Order.user_id == user_id).order_by(Order.id)).all()
        return {"cart": [{"dish_id": item.dish_id, "quantity": item.quantity} for item in cart],
                "orders": [{"total": order.total, "address": order.delivery_address, "eta_minutes": order.eta_minutes,
                            "items": [{"dish_id": item.dish_id, "quantity": item.quantity} for item in order.items]}
                           for order in orders]}


def converse(http, listener: Listener, intent: dict, kind: str) -> dict:
    """A new user with the profile of the intent, and the whole conversation."""
    from app import agent, chat, main
    chat.messages_per_ip.reset()  # our own limits are meant for strangers, not for 40 tests in a row
    main.eval_tokens_per_ip.reset()
    token = http.post("/api/eval/token", json=intent["profile"] | {"address": ADDRESS}).raise_for_status().json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    user_id = http.get("/api/me", headers=headers).json()["id"]
    listener.take()  # forget what came before

    turns, text = [], intent["text"]
    while text:
        turn = send(http, headers, f"intent-{intent['id']}-chat", text)
        state = shop_state(user_id)
        turn["orders_so_far"] = len(state["orders"])
        turns.append(turn)
        text = next_message(kind, turns)
    calls, trouble, waited = listener.take()
    no_model = turns[-1]["failed"] == agent.CANNOT_ANSWER  # every model was at its limit, down or too slow
    turns[-1]["crashed"] = bool(turns[-1]["failed"]) and not no_model
    return {**state, "address": ADDRESS, "turns": turns, "model_calls": calls, "provider_trouble": trouble,
            "waited_seconds": waited, "infrastructure_error": no_model}


# ---------- All of them ----------

def start_server() -> str:
    import uvicorn

    from app.main import app
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return f"http://127.0.0.1:{port}"


def code_version() -> str:
    """Changes with every change of the app, so the report can tell which code a result belongs to."""
    files = sorted((FOLDER.parent / "app").glob("*.py"))
    return hashlib.sha256(b"".join(f.read_bytes().replace(b"\r\n", b"\n") for f in files)).hexdigest()[:8]


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def save(path: Path, record: dict) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


def still_to_do(records: list[dict], again: list[int], everything: list[dict]) -> list[dict]:
    if again:
        return [intent for intent in everything if intent["id"] in again]
    done = {r["id"] for r in records if not r["infrastructure_error"]}
    return [intent for intent in everything if intent["id"] not in done]


def shortest_rest(models: list) -> float:
    """Seconds until the first model may be asked again."""
    return max(0.0, min(model.paused_until for model in models) - time.monotonic())


def run(options, path: Path) -> bool:
    """Returns False if the providers stopped us before the end."""
    import httpx2

    from app import llm
    from app.seed import prepare_database

    from .judge import INTENTS, judge, kind_of
    if not llm.MODELS:
        sys.exit("No model key in .env. Try --practice.")
    prepare_database()
    listener = Listener()
    listener.install(llm)
    todo = still_to_do(read(path), options.again, INTENTS)[:options.limit]
    print(f"{len(todo)} intents to run, code {code_version()}")

    with httpx2.Client(base_url=start_server(), timeout=200) as http:
        for number, intent in enumerate(todo):
            if number and not options.practice:
                time.sleep(PAUSE_SECONDS)
            for attempt in range(1, TRIES + 1):
                result = converse(http, listener, intent, kind_of(intent))
                record = {"id": intent["id"], "at": datetime.now(UTC).isoformat(timespec="seconds"), "code": code_version(),
                          "note": options.note, **result}
                if not result["infrastructure_error"]:
                    break
                save(path, record)  # it counts as an infrastructure error, not as an answer of Genie
                rest = shortest_rest(llm.MODELS)
                print(f"{intent['id']:3}  no model could answer; the first one is back in {rest:.0f} s")
                if rest > LONGEST_REST or attempt == TRIES:
                    return False
                time.sleep(rest + 5)
            verdict = judge(intent, result)
            save(path, record | verdict)
            print(f"{intent['id']:3}  {'ok  ' if verdict['success'] else 'FAIL'}  {verdict['kind']:18}  {intent['text'][:45]:45}  "
                  f"{'; '.join(verdict['problems'])}", flush=True)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--practice", action="store_true", help="the scripted model instead of the real ones")
    parser.add_argument("--limit", type=int, help="at most this many intents")
    parser.add_argument("--again", type=lambda text: [int(n) for n in text.split(",")], default=[], help="run these ids once more")
    parser.add_argument("--note", default="", help="what was changed since the failed run")
    parser.add_argument("--report", action="store_true", help="run nothing")
    options = parser.parse_args()
    if options.again and not options.note:
        parser.error("--again needs a --note that says what was changed")
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles do not always know ₹

    name = "practice" if options.practice else "real"
    path = FOLDER / "results" / f"{name}.jsonl"
    finished = True
    if not options.report:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            # Before the app reads its settings, so .env cannot point this at another database.
            os.environ |= {"DATABASE_URL": f"sqlite:///{folder}/evals.db", "SIMULATOR_SPEED": "1",
                           "GENIE_FAKE_MODEL": "1" if options.practice else ""}
            finished = run(options, path)
            from app.db import engine
            engine.dispose()  # Windows cannot delete a file that is open

    from .report import write_report
    print(write_report(read(path), FOLDER / "results" / f"{name}.md"))
    if not finished:
        print("\nStopped: no model has quota left. Every finished intent is saved. Go on later with:\n    python -m evals.run")


if __name__ == "__main__":
    main()
