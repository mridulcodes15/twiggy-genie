"""The agent's side of the MCP tools: calling them, and wording the results for the model and for people."""
import json
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx2
from mcp import Client, MCPError
from mcp.client.streamable_http import streamable_http_client

from .catalogue import SPICE_WORDS, by_name, worth
from .mcp_server import mcp_app
from .schemas import MenuDish
from .sides import is_side
from .simulator import FINISHED

TOOL_SECONDS = 15

# The MCP tools that the model calls directly.
MODEL_TOOLS = ("search_restaurants", "get_menu", "add_restriction", "track_order", "cancel_order")

# Our code fills this one in itself: a swap stays at the restaurant of the cart.
HIDDEN_FIELDS = ("restaurant_id",)

# For the cart it has this one. It names the cart it wants, and agent.py makes the MCP calls for it: update_cart,
# add_to_cart and preview_order. One step instead of three or four, and every step costs the whole prompt again.
# There is no tool for ordering, on purpose: only agent.py calls place_order, after a real yes.
MAX_DISHES = 6
SET_CART = {
    "name": "set_cart",
    "description": "Make the cart exactly this and show it to the user as a preview.",
    "parameters": {"type": "object", "required": ["dishes"], "properties": {
        "dishes": {"type": "array", "description": "All dishes of the cart. What is missing is removed.",
                   "items": {"type": "object", "required": ["dish_id", "quantity"], "properties": {
                       "dish_id": {"type": "string"}, "quantity": {"type": "integer"}}}},
        "max_total": {"type": ["integer", "null"], "description": "The user's price limit, if they named one."},
    }},
}

# Said while the tool runs.
DOING = {
    "search_restaurants": "Checking open places",
    "get_menu": "Opening the menu",
    "add_to_cart": "Adding to your cart",
    "update_cart": "Changing your cart",
    "view_cart": "Looking at your cart",
    "preview_order": "Working out the total",
    "place_order": "Sending your order",
    "list_orders": "Looking at your past orders",
    "order_again": "Filling your cart with that order",
    "add_restriction": "Updating your food rules",
    "track_order": "Checking your order",
    "cancel_order": "Cancelling your order",
}


@dataclass
class ToolResult:
    ok: bool
    data: dict  # the tool's structured answer, empty if it refused
    refusal: str = ""  # why not, in words


class Shop:
    """One signed-in user's connection to our MCP server."""

    def __init__(self, client: Client):
        self._client = client

    async def tools_for_model(self) -> list[dict]:
        """Names, descriptions and inputs. They come from the server, so they are never out of date."""
        listed = await self._client.list_tools()
        return [short_tool(t.name, t.description, t.input_schema)
                for t in listed.tools if t.name in MODEL_TOOLS] + [SET_CART]

    async def call(self, name: str, arguments: dict) -> ToolResult:
        try:
            result = await self._client.call_tool(name, arguments)
        except (MCPError, TimeoutError, httpx2.HTTPError):
            return ToolResult(False, {}, "The shop did not answer")
        if result.is_error:
            text = " ".join(getattr(part, "text", "") for part in result.content)
            return ToolResult(False, {}, text.removeprefix(f"Error executing tool {name}: "))  # the SDK adds that
        return ToolResult(True, result.structured_content)


@asynccontextmanager
async def open_shop(token: str):
    """A real MCP client with the user's own token. It speaks HTTP to /mcp, but inside this program:
    the login check, the input checks and the tools all run, and no network or own address is needed."""
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=mcp_app),
                                  headers={"Authorization": f"Bearer {token}"}) as http:
        transport = streamable_http_client("http://genie/mcp", http_client=http)
        async with Client(transport, read_timeout_seconds=TOOL_SECONDS) as client:
            yield Shop(client)


# ---------- For the model: few words, because every step sends everything again and free plans allow little ----------

MAX_PLACES = 4
MAX_DISHES_PER_PLACE = 2
MAX_DISHES_ONE_PLACE = 6


def short_tool(name: str, description: str, schema: dict) -> dict:
    """The server's own description, without what a model does not need: titles, defaults, and everything
    after the first line."""
    required = schema.get("required", [])
    fields = {}
    for field, full in schema.get("properties", {}).items():
        if field in HIDDEN_FIELDS and name == "search_restaurants":
            continue
        kind = next((part for part in full.get("anyOf", []) if part.get("type") != "null"), full)
        # Models like to send null for "not given", and Groq refuses the whole answer if that is not allowed.
        fields[field] = {"type": kind["type"] if field in required else [kind["type"], "null"]}
        if "items" in kind:
            fields[field]["items"] = {"type": kind["items"]["type"]}
        if "enum" in kind:
            fields[field]["enum"] = kind["enum"] + ([] if field in required else [None])
        if text := full.get("description") or kind.get("description"):
            fields[field]["description"] = text
    return {"name": name, "description": description.split("\n")[0],
            "parameters": {"type": "object", "properties": fields, "required": required}}


def with_options(dishes: list[dict]) -> list[dict]:
    """One entry for each name: the default dish. Under "options" it has the others with that name, each only once if
    they do not differ in price, time or spice."""
    result = []
    for default, *others in by_name([MenuDish(**dish) for dish in dishes]):
        different = {(d.price, d.eta_minutes, SPICE_WORDS[d.spice_level]): d for d in reversed([default, *others])}
        options = [d.model_dump() for d in others if d in different.values()]
        result.append(default.model_dump() | {"options": options})
    return result


def _dish_line(dish: dict) -> str:
    allergens = f" [{', '.join(dish['allergens'])}]" if dish["allergens"] else ""
    options = "".join(f"; or {d['id']} ₹{d['price']} spice {d['spice_level']}/5 {d['eta_minutes']}min" for d in dish["options"])
    return (f"{dish['id']} {dish['name']} ₹{dish['price']} spice {dish['spice_level']}/5 {dish['rating']}* "
            f"{dish['eta_minutes']}min{allergens}{options}")


def _cart_lines(cart: dict) -> list[str]:
    if not cart["items"]:
        return ["Cart: empty"]
    return [f"Cart from {cart['restaurant']['id']} {cart['restaurant']['name']}, total ₹{cart['total']}:",
            *[f"{i['quantity']} x {i['dish_id']} {i['name']} ₹{i['unit_price']} spice {i['spice_level']}/5"
              for i in cart["items"]],
            *[f"PROBLEM: {problem}" for problem in cart["problems"]]]


STATUS_WORDS = {"PLACED": "placed, the restaurant has not accepted it yet", "ACCEPTED": "accepted by the restaurant",
                "PREPARING": "being prepared", "OUT_FOR_DELIVERY": "out for delivery", "DELIVERED": "delivered",
                "CANCELLED": "cancelled"}


def ranked(places: list[dict]) -> list[dict]:
    """Search results with the best dishes first, by rating and delivery time, and the places in the order of their best.
    Same-named dishes are one entry: see with_options()."""
    def rank(dish: dict) -> float:
        return worth(dish["rating"], dish["eta_minutes"])

    places = [place | {"dishes": sorted(with_options(place["dishes"]), key=rank, reverse=True)} for place in places]
    return sorted(places, key=lambda place: rank(place["dishes"][0]), reverse=True)


def for_model(name: str, result: ToolResult) -> str:
    if not result.ok:
        return "REFUSED: " + result.refusal
    data = result.data
    if name == "search_restaurants":
        places = ranked(data["restaurants"])
        lines = [data["note"]] if data["note"] else []
        for place in places[:MAX_PLACES]:
            lines.append(f"{place['id']} {place['name']}, {place['cuisine']}, {place['rating']}*")
            lines += [_dish_line(dish) for dish in place["dishes"][:MAX_DISHES_ONE_PLACE if len(places) == 1 else MAX_DISHES_PER_PLACE]]
        if len(places) > MAX_PLACES:
            lines.append(f"(+{len(places) - MAX_PLACES} places)")
    elif name == "get_menu":
        lines = [data["restaurant"]["name"] + ("" if data["restaurant"]["is_open"] else ", CLOSED")]
        dishes = with_options([d for d in data["dishes"] if d["allowed"]])
        lines += [_dish_line(dish) for dish in dishes if not is_side(dish["id"])]
        if sides := [_dish_line(dish) for dish in dishes if is_side(dish["id"])]:
            lines += ["Sides, only for a user who asks for them:", *sides]
        if blocked := {dish["name"] for dish in data["dishes"] if not dish["allowed"]}:
            lines.append("Not allowed for this user: " + ", ".join(sorted(blocked)))
    elif name == "add_restriction":
        lines = [f"Saved. Diet {data['diet']}, allergens: {', '.join(data['allergens']) or 'none'}",
                 *[f"PROBLEM in the cart: {problem}" for problem in data["cart_problems"]]]
        if data["unknown_allergens"]:
            lines.append(f"Our data says nothing about {', '.join(data['unknown_allergens'])}, so now every dish is refused.")
    elif name == "preview_order":
        lines = _cart_lines(data["cart"])
    elif name in ("track_order", "cancel_order"):
        lines = [f"Order {data['id']}, {data['restaurant_name']}, ₹{data['total']}: {STATUS_WORDS[data['status']]}"]
        if data["status"] not in FINISHED:  # "cancelled, can cancel: no" made a model say that cancelling had failed
            lines[0] += f", {data['minutes_left']} min left, can {'still' if data['can_cancel'] else 'no longer'} be cancelled"
    else:
        lines = _cart_lines(data)
    return "\n".join(lines) or "Nothing found."


# ---------- For people ----------

def _count(number: int, word: str) -> str:
    return f"{number} {word}" + ("" if number == 1 else "s")


# What was tried, if the shop refused or found nothing. The reason comes after it.
TRIED = {
    "search_restaurants": "Searched for dishes",
    "get_menu": "Tried to open the menu",
    "add_to_cart": "Tried to add a dish",
    "update_cart": "Tried to change your cart",
    "view_cart": "Tried to look at your cart",
    "preview_order": "Tried to preview your order",
    "place_order": "Tried to place your order",
    "list_orders": "Tried to look at your past orders",
    "order_again": "Tried to order that again",
    "add_restriction": "Tried to save your food rules",
    "track_order": "Tried to check your order",
    "cancel_order": "Tried to cancel your order",
}


def for_people(reason: str) -> str:
    """The shop's reason without what only programs need: dish ids, and "Not allowed", which is clear already."""
    return re.sub(r" \([DS]\d+\)|Not allowed: |This order cannot be placed\. ", "", reason)


def summary(name: str, arguments: dict, result: ToolResult, removed: str = "") -> str:
    """One line for the "What I did" list: what was done, not what came out. Genie's words and the cards say that.
    removed: the name of a dish that went out of the cart. The result does not have it any more."""
    data = result.data
    if not result.ok:
        return f"{TRIED[name]}: {for_people(result.refusal)}"
    if name == "search_restaurants":
        return f"{TRIED[name]}: {for_people(data['note'])}" if data["note"] else f"Found {_count(len(data['restaurants']), 'open place')}"
    if name == "get_menu":
        return f"Read the menu of {data['restaurant']['name']}"
    if name in ("add_to_cart", "update_cart"):
        dish = next((item["name"] for item in data["items"] if item["dish_id"] == arguments["dish_id"]), None)
        if dish is None:
            return f"Took {removed or 'a dish'} out of your cart"
        return f"Added {dish} to your cart" if name == "add_to_cart" else f"Changed {dish} to {arguments['quantity']}"
    if name == "view_cart":
        return "Looked at your cart"
    if name == "add_restriction":
        never = f", never {', '.join(data['allergens'])}" if data["allergens"] else ""
        return f"Saved your food rules: {data['diet']}{never}"
    if name == "preview_order":
        return "Previewed your order"
    if name == "place_order":
        return f"Placed order {data['order']['id']}" if data["placed"] else "Held back a big order until your second yes"
    if name == "list_orders":
        return "Looked at your past orders"
    if name == "order_again":
        number = arguments["order_id"]
        return f"Put order {number} in your cart" if data["added"] else f"Kept your cart, and asked before putting order {number} in"
    if name == "cancel_order":
        return f"Cancelled order {data['id']}"
    return f"Checked order {data['id']}: {data['status'].replace('_', ' ').lower()}"


def details(name: str, arguments: dict, result: ToolResult) -> dict:
    """The raw input and output, for the "show details" view. Confirmation ids stay on the server."""
    def without_ids(value: dict) -> dict:
        return {key: item for key, item in value.items() if key != "confirmation_id"}

    return {"input": without_ids(arguments),
            "output": without_ids(result.data) if result.ok else {"refused": result.refusal}}


def read_arguments(text: str) -> dict | None:
    """The model's JSON, or None if it is not a JSON object. Models write null for "not given"."""
    try:
        arguments = json.loads(text or "{}")
    except ValueError:
        return None
    if not isinstance(arguments, dict):
        return None
    return {key: value for key, value in arguments.items() if value is not None}
