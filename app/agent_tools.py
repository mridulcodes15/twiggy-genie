"""The agent's side of the MCP tools: calling them, and wording the results for the model and for people."""
import json
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx2
from mcp import Client, MCPError
from mcp.client.streamable_http import streamable_http_client

from .mcp_server import mcp_app

TOOL_SECONDS = 15

# What the model may call. place_order is missing on purpose: only agent.py calls it, after a real yes.
MODEL_TOOLS = ("search_restaurants", "get_menu", "add_to_cart", "update_cart", "view_cart", "preview_order",
               "track_order", "cancel_order")

# Said while the tool runs.
DOING = {
    "search_restaurants": "Checking open places",
    "get_menu": "Opening the menu",
    "add_to_cart": "Adding to your cart",
    "update_cart": "Changing your cart",
    "view_cart": "Looking at your cart",
    "preview_order": "Working out the total",
    "place_order": "Sending your order",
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
        """Names, descriptions and inputs, as the server itself describes them."""
        listed = await self._client.list_tools()
        return [{"name": t.name, "description": t.description, "parameters": t.input_schema}
                for t in listed.tools if t.name in MODEL_TOOLS]

    async def call(self, name: str, arguments: dict) -> ToolResult:
        try:
            result = await self._client.call_tool(name, arguments)
        except (MCPError, TimeoutError, httpx2.HTTPError):
            return ToolResult(False, {}, "The shop did not answer")
        if result.is_error:
            return ToolResult(False, {}, " ".join(getattr(part, "text", "") for part in result.content))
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


# ---------- For the model: short lines instead of long JSON, because free plans allow few tokens ----------

MAX_PLACES = 12
MAX_DISHES_PER_PLACE = 6


def _dish_line(dish: dict) -> str:
    if not dish["allowed"]:
        return f"{dish['id']} {dish['name']} | NOT ALLOWED: {dish['reason']}"
    return " | ".join([
        f"{dish['id']} {dish['name']}", f"₹{dish['price']}", dish["veg_type"],
        f"spice {dish['spice_level']}", f"rated {dish['rating']}", f"{dish['eta_minutes']} min",
        *(["contains " + ", ".join(dish["allergens"])] if dish["allergens"] else []),
    ])


def _place_line(place: dict) -> str:
    return f"{place['id']} {place['name']} | {place['cuisine']} | rated {place['rating']}"


def _cart_lines(cart: dict) -> list[str]:
    if not cart["items"]:
        return ["The cart is empty."]
    return [
        "Cart from " + _place_line(cart["restaurant"]),
        *[f"{i['quantity']} x {i['dish_id']} {i['name']} at ₹{i['unit_price']}" for i in cart["items"]],
        f"Total ₹{cart['total']}, delivery in {cart['eta_minutes']} min",
        *[f"PROBLEM: {problem}" for problem in cart["problems"]],
    ]


def for_model(name: str, result: ToolResult) -> str:
    if not result.ok:
        return "REFUSED: " + result.refusal
    data = result.data
    if name == "search_restaurants":
        lines = [data["note"]] if data["note"] else []
        for place in data["restaurants"][:MAX_PLACES]:
            lines.append(f"{_place_line(place)} | {place['matching_dishes']} matching dishes from "
                         f"₹{place['price_from']} | from {place['eta_minutes']} min")
            lines += ["  " + _dish_line(dish) for dish in place["dishes"][:MAX_DISHES_PER_PLACE]]
        if len(data["restaurants"]) > MAX_PLACES:
            lines.append(f"and {len(data['restaurants']) - MAX_PLACES} more places. Use more filters to see them.")
    elif name == "get_menu":
        lines = [_place_line(data["restaurant"]) + ("" if data["restaurant"]["is_open"] else " | CLOSED")]
        lines += [_dish_line(dish) for dish in data["dishes"]]
    elif name == "preview_order":
        lines = _cart_lines(data["cart"])
    elif name in ("track_order", "cancel_order"):
        lines = [f"Order {data['id']} from {data['restaurant_name']}: {data['status']}, "
                 f"{data['minutes_left']} min left, total ₹{data['total']}, can cancel: {data['can_cancel']}"]
    else:
        lines = _cart_lines(data)
    return "\n".join(lines)


# ---------- For people ----------

def _count(number: int, word: str) -> str:
    return f"{number} {word}" + ("" if number == 1 else "s")


def summary(name: str, result: ToolResult) -> str:
    """One line for the chat, when the tool is done."""
    if not result.ok:
        return result.refusal
    data = result.data
    if name == "search_restaurants":
        return f"Found {_count(len(data['restaurants']), 'open place')}"
    if name == "get_menu":
        return f"Read the menu at {data['restaurant']['name']}"
    if name in ("add_to_cart", "update_cart", "view_cart"):
        return f"Your cart: {_count(sum(i['quantity'] for i in data['items']), 'item')}, ₹{data['total']}"
    if name == "preview_order":
        return f"The total is ₹{data['cart']['total']}"
    if name == "place_order":
        return f"Order {data['order']['id']} is placed" if data["placed"] else "Held back: big orders need a second yes"
    return f"Order {data['id']} is {data['status'].replace('_', ' ').lower()}"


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
