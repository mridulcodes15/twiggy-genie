"""Which old order is meant by "my usual", "same as last time" or "what I had on Friday"?

Plain code and no language model: it works the same every time, costs no message, and no provider gets the whole list
of somebody's orders. Everything here works on the answer of list_orders(): dicts, the newest order first.
"""
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from difflib import get_close_matches

from .catalogue import word_set

INDIA = timezone(timedelta(hours=5, minutes=30))  # "Friday" is the user's Friday, and all our cities have this time
CHOICES = 3  # in the one question that we ask
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

_DAY = rf"(?:{'|'.join(DAYS)}|yesterday|last night|last week)"
_USUAL = re.compile(r"\busuals?\b(?!\s+(?:budget|time|address))|\bmy regular order\b|\bi always (?:order|have|get|eat)\b|\bwhat i (?:usually|normally)\b", re.IGNORECASE)
_LAST = re.compile(r"\bsame order\b|\bsame (?:(?:thing|food)s? )?(?:as|like|again)\b|\b(?:as|like|from|had|ate|got|ordered) last time\b|\blast time wal[ai]\b"
                   r"|\bre-?order\b|\brepeat\b.*\b(?:order|meal|that|it|time)\b|\border (?:it|that|this|the same)(?: thing)? again\b"
                   r"|\b(?:last|previous) (?:order|meal)\b.*\bagain\b|^\W*(?:(?:order|my|the) )*(?:last|previous) (?:order|meal)(?: please)?\W*$"
                   r"|\bpichh?li baar\b|\bwahi\b", re.IGNORECASE)
# "What I had on Friday" is a wish. "I ordered this on Friday and it was cold" is not: there, nothing comes before the "I".
_ON_A_DAY = re.compile(rf"\w (?:i|we) (?:had|ate|got|ordered)\b.*\b{_DAY}\b|\b(?:same|repeat)\b.*\b{_DAY}\b|\b{_DAY}\b.*\bagain\b"
                       rf"|\b{_DAY}(?:'?s)? (?:order|meal|dinner|lunch|food)\b", re.IGNORECASE)
# These are about something else: where the food is, a complaint, or a wish for another dish.
_NOT_AGAIN = re.compile(r"\b(?:track|cancel|where|when|status|late|cold|refund|else|different|other than|something|anything|not|never)\b"
                        r"|n't\b", re.IGNORECASE)
# "What did I have last week?" is a question and no wish, so it gets a list and changes no cart.
_QUESTION = re.compile(r"\bwhat (?:all )?(?:did|have|had) (?:i|we) (?:order|have|had|eat|eaten|get|got)(?:ed)?\b|\border history\b"
                       r"|\b(?:past|old|previous|earlier) orders\b|\b(?:show|see|list) (?:me )?(?:all )?my orders\b", re.IGNORECASE)
# More than the old order: "my usual, but make it two".
_CHANGES = re.compile(r"\b(?:but|without|extra|add|plus|for (?:two|three|four|five|six|\d+)|make it|under|within|less|more|spic\w+|mild\w*)\b", re.IGNORECASE)

_PLACES = [re.compile(rf"\W*(?:(?:the|number|option|order) )*(?:{words})(?: one)?(?: please)?\W*", re.IGNORECASE)
           for words in ("1|first|1st", "2|second|2nd", "3|third|3rd")]


# "My ususal" and "same agian". "Usually" and "sundae" are here so that they stay what they are.
_KNOWN = [*DAYS, "yesterday", "usual", "usually", "sundae", "same", "last", "time", "again", "order", "ordered", "repeat"]


def _spelled(text: str) -> str:
    """With small spelling mistakes in the words above corrected, and simple quotes."""
    def correct(found: re.Match) -> str:
        return next(iter(get_close_matches(found[0].lower(), _KNOWN, n=1, cutoff=0.8)), found[0])
    return re.sub(r"[A-Za-z]{4,}", correct, text.replace("’", "'"))


def means_old_order(text: str) -> bool:
    text = _spelled(text)
    return bool((_USUAL.search(text) or _LAST.search(text) or _ON_A_DAY.search(text)) and not _NOT_AGAIN.search(text))


def asks_for_list(text: str) -> bool:
    return bool(_QUESTION.search(text) and not _NOT_AGAIN.search(text.replace("’", "'")))


def to_show(text: str, orders: list[dict], now: int) -> list[dict]:
    """The answer to that question: the orders of the day that it names, or else simply the latest ones."""
    found = _on_the_day(_spelled(text), orders, datetime.fromtimestamp(now, INDIA).date(), all_weeks=False)
    return (orders if found is None else found)[:CHOICES]


def asks_for_changes(text: str) -> bool:
    return bool(_CHANGES.search(text))


def _date(order: dict):
    return datetime.fromisoformat(order["placed_at"]).astimezone(INDIA).date()


def when(order: dict) -> str:
    """'Friday 18 December'"""
    date = _date(order)
    return f"{date:%A} {date.day} {date:%B}"


def in_words(order: dict) -> str:
    """'2 x Dal Makhani from Spice House 64, on Friday 18 December'"""
    dishes = ", ".join(f"{item['quantity']} x {item['name']}" for item in order["items"])
    return f"{dishes} from {order['restaurant_name']}, on {when(order)}"


def _by_dishes(orders: list[dict]) -> list[list[dict]]:
    """Orders with the same dishes belong together, whatever the quantity. The group with the newest order comes first."""
    groups = defaultdict(list)
    for order in orders:
        groups[frozenset(item["dish_id"] for item in order["items"])].append(order)
    return list(groups.values())


def _on_the_day(text: str, orders: list[dict], today, all_weeks: bool) -> list[dict] | None:
    """Only the orders of the day that the text names. None if it names none."""
    text = text.lower()
    if re.search(r"\b(?:yesterday|last night)\b", text):
        return [order for order in orders if _date(order) == today - timedelta(days=1)]
    if "last week" in text:  # from Monday of last week until yesterday: on a Friday, people mean this Monday too
        monday = today - timedelta(days=today.weekday() + 7)
        return [order for order in orders if monday <= _date(order) < today]
    day = next((number for number, name in enumerate(DAYS) if name in text), None)
    if day is None:
        return None
    found = [order for order in orders if _date(order).weekday() == day]
    found = [order for order in found if _date(order) != today] or found  # on a Friday, "on Friday" is last week
    return found if all_weeks else [order for order in found if _date(order) == _date(found[0])]


def find(text: str, orders: list[dict], now: int) -> tuple[list[dict], bool]:
    """The orders that can be meant, and whether they fit what was said. One order: that is it. More: ask which.
    A cancelled order was never eaten, so it is nobody's usual."""
    text = _spelled(text)
    orders = [order for order in orders if order["status"] != "CANCELLED"]
    usual = bool(_USUAL.search(text))

    asked, fits = orders, True
    named_day = _on_the_day(text, orders, datetime.fromtimestamp(now, INDIA).date(), all_weeks=usual)
    if named_day is not None:
        asked, fits = named_day or orders, bool(named_day)
    named = [order for order in asked if word_set(text) & word_set(" ".join(item["name"] for item in order["items"]))]
    asked = named or asked  # "the same biryani as last time"

    groups = _by_dishes(asked)
    if usual and fits:
        most = max(map(len, groups), default=0)
        often = [group for group in groups if len(group) == most]
        groups = often if len(often) == 1 else groups  # twice the same and once something else: the usual is clear
    elif fits and named_day is None and _LAST.search(text):
        groups = groups[:1]
    return [group[0] for group in groups[:CHOICES]], fits


def choose(text: str, options: list[dict]) -> dict | None:
    """The answer to "Which one?": "the second", "the biryani" or "Friday". None if it is not clear, or about something else."""
    for order, place in zip(options, _PLACES):
        if place.fullmatch(text):
            return order
    if len(text.split()) > 6 or _NOT_AGAIN.search(text):
        return None
    common = [word_set(text) & word_set(in_words(order)) - {"x", "from", "on"} for order in options]
    best = max(map(len, common), default=0)
    found = [order for order, same in zip(options, common) if best and len(same) == best]
    return found[0] if len(found) == 1 else None
