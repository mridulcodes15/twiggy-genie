"""Practice mode: a pretend language model, so that the whole app can be tried without a key or quota.

    GENIE_FAKE_MODEL=1

Only the model is replaced. It looks for a few words and calls the same tools that a real model would. The shop, the
safety checks, the preview and the yes are the real ones.

It is for your own computer only. The switch is an environment variable that is read once, when the program starts, so
no request can change it. And the program refuses to start if practice mode is on and this looks like a real server.
"""
import asyncio
import json
import logging
import os
import re
from collections.abc import Callable, Mapping

from .settings import host_signs

log = logging.getLogger("genie")


def production_signs(environment: Mapping[str, str], database_url: str) -> list[str]:
    """Practice mode is even stricter than host_signs(): a real database is enough to refuse."""
    signs = host_signs(environment)
    if not database_url.startswith("sqlite"):
        signs.append("the database is not a local SQLite file")
    return signs


def make_practice_model(database_url: str) -> "PracticeModel":
    if signs := production_signs(os.environ, database_url):
        reason = "GENIE_FAKE_MODEL=1 is only for your own computer, and this looks like production: " + ", ".join(signs)
        log.critical(reason)
        raise RuntimeError(reason)
    log.warning("PRACTICE MODE: Genie's answers are scripted. No language model is asked.")
    return PracticeModel()


# ---------- What the pretend model understands ----------

UNCLEAR = "Happy to! What are you in the mood for: a dish, or something like spicy or sweet?"
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
SMALL_WORDS = set("a an the some something please i want would like to get me us order add also show for with under at in of and "
                  "office home my good best veg food eat dinner lunch hungry nice can you have need "
                  "fast quick quickly cheap budget within is fine no not wait actually instead swap change it one more people person repeat last too tonight today now plz pls "
                  "hi hello hey thanks bhook lagi hai kuch khana khilao chahiye kar do bhai yaar mujhe dedo".split())
HINDI = {"teekha": "spicy", "meetha": "sweet", "chiken": "chicken", "panner": "paneer", "buter": "butter", "biriyani": "biryani"}
DISH = re.compile(r"\b([DS]\d{4}) ([^₹;]+?) ₹")  # in the tool results: see agent_tools.py


def _quantity(text: str) -> int | None:
    """None if the message names no number, for example in "swap it for something mild"."""
    found = re.search(r"\b(?:for|make it|times) (\d+|\w+)", text)
    word = found.group(1) if found else ""
    return min(int(word), 50) if word.isdigit() else NUMBERS.get(word)


def _filters(text: str) -> dict:
    """'something spicy under ₹400' -> {'spice_min': 4, 'max_price': 400}"""
    filters = {}
    if limit := re.search(r"under\s*(?:₹|rs\.?)?\s*(\d+)", text):
        filters["max_price"] = int(limit.group(1))
    if "fast" in text or "quick" in text:
        filters["max_eta_minutes"] = 30
    if "cheap" in text:
        filters["max_price"] = 200
    if "less spicy" in text or "mild" in text:
        filters["spice_max"] = 1 if "mild" in text else 2
    elif "medium spicy" in text:
        filters |= {"spice_min": 2, "spice_max": 3}
    elif "spicy" in text:
        filters["spice_min"] = 4
    elif "sweet" in text or "dessert" in text:
        filters["cuisine"] = "Desserts"
    else:
        words = re.findall(r"[a-z]+", re.sub(r"\bfor \w+|\bunder\D*\d+", "", text))
        if dish := " ".join(word for word in words if word not in SMALL_WORDS):
            filters["dish"] = dish
    return filters


class PracticeModel:
    """Has the same reply() as the real models in llm.py. It remembers nothing: all it needs is in the messages."""
    model = "practice"
    paused_until = 0.0

    async def reply(self, messages: list[dict], tools: list[dict], on_text: Callable[[str], None]):
        from .llm import Reply, ToolCall  # here, because llm.py imports this file

        await asyncio.sleep(0.6)  # so that "Genie is thinking" can be seen
        answer = self.decide(messages)
        if isinstance(answer, str):
            for word in re.findall(r"\S+\s*", answer):
                on_text(word)
                await asyncio.sleep(0.03)
            return Reply(text=answer, model=self.model)
        name, arguments = answer
        call = ToolCall(id=f"practice_{len(messages)}", name=name, arguments=json.dumps(arguments))
        return Reply(tool_calls=[call], model=self.model)

    def decide(self, messages: list[dict]) -> str | tuple[str, dict]:
        """The next step: some words for the user, or a tool with its arguments."""
        facts = messages[0]["content"]
        start = max(i for i, message in enumerate(messages) if message["role"] == "user")
        text = " ".join(HINDI.get(word, word) for word in messages[start]["content"].lower().split())
        results = [message["content"] for message in messages[start:] if message["role"] == "tool"]
        cart = {dish: int(quantity) for quantity, dish in re.findall(r"(\d+) x ([DS]\d{4})", facts)}

        if re.search(r"\btrack|where is|where's|\bcancel", text):
            order = re.search(r"Latest order id: (\d+)", facts)
            if not order:
                return "There's no order on the way yet. Shall we fix that?"
            if results:
                if results[-1].startswith("REFUSED"):
                    return results[-1].removeprefix("REFUSED: ") + "."
                return "It's cancelled. Nothing will be delivered." if "cancel" in text else "Here is where it stands."
            return ("cancel_order" if "cancel" in text else "track_order"), {"order_id": int(order.group(1))}

        if "make it" in text or "swap" in text:
            if not cart:
                return "Your cart is empty. What would you like?"
            if "make it" in text:
                if results:  # we get here only if the shop refused, for example because of the price limit
                    return results[-1].removeprefix("REFUSED: ")
                if not (quantity := _quantity(text)):
                    return "How many would you like?"
                return "set_cart", {"dishes": [{"dish_id": dish, "quantity": quantity} for dish in cart]}

        if re.fullmatch(r"\W*(yes|no|ok|okay|sure|please|thanks|\W)+", text):  # agent.py answers these where it can
            return "Tell me a dish or a taste, and I'll look for it."

        if "allerg" in text:  # agent.py has noted it already
            return "Noted, and it stays in your profile. What would you like to eat?"

        filters = _filters(text)
        if not filters:
            return UNCLEAR
        if not results:
            return "search_restaurants", filters
        found = DISH.findall(results[-1])
        if results[-1].startswith("REFUSED"):
            return results[-1].removeprefix("REFUSED: ")
        if not found:  # the reason is the first line, for example an allergen
            return results[-1].split("\n")[0] + " Would you like something else?"
        swaps = re.search(r"\b(swap|instead|change|less)\b", text)
        adds = re.search(r"\b(add|also)\b", text)
        dish_id = next((dish for dish, _ in found if dish not in cart), found[0][0]) if swaps else found[0][0]
        quantity = _quantity(text) or (max(cart.values()) if swaps and cart else 1)  # a swap keeps the number of portions
        kept = {dish: number for dish, number in cart.items() if adds and dish != dish_id}
        return "set_cart", {"dishes": [{"dish_id": dish, "quantity": number} for dish, number in {**kept, dish_id: quantity}.items()],
                            "max_total": filters.get("max_price") if quantity == 1 and not kept else None}
