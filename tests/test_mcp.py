"""Talks to a real server process with the official SDK client, as an AI assistant would."""
import asyncio
import os
import socket
import subprocess
import sys
import time

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order",
         "track_order", "cancel_order", "update_cart", "add_restriction", "list_orders", "order_again"}


@pytest.fixture(scope="module")
def server(database, tmp_path_factory):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))  # 0 = any free port
        port = s.getsockname()[1]
    folder = tmp_path_factory.mktemp("mcp")
    url = f"http://127.0.0.1:{port}"
    with open(folder / "server.log", "w") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
            env=os.environ,  # DATABASE_URL points at the test database: see conftest.py
            stdout=log, stderr=log)
        try:
            for _ in range(120):
                try:
                    httpx2.get(url + "/api/me")
                    break
                except httpx2.TransportError:
                    time.sleep(0.25)
            else:
                pytest.fail((folder / "server.log").read_text())
            yield url
        finally:
            process.terminate()
            process.wait()


@pytest.fixture
def new_token(server):
    def make(diet="nonveg", allergens=(), city="Bengaluru", budget=500):
        profile = {"diet": diet, "allergens": list(allergens), "city": city, "budget": budget}
        return httpx2.post(server + "/api/eval/token", json=profile).json()["token"]
    return make


def with_client(server, token, action):
    """Connects, runs `await action(client)` and disconnects."""
    async def go():
        async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as http:
            async with Client(streamable_http_client(server + "/mcp", http_client=http)) as client:
                return await action(client)
    return asyncio.run(go())


async def ok(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content
    return result.structured_content


async def refused(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    assert result.is_error, result.structured_content
    return result.content[0].text


def test_restrictions_only_get_stricter(server, new_token):
    async def action(client):
        await ok(client, "add_to_cart", dish_id="D0010")
        old = await ok(client, "preview_order")
        saved = await ok(client, "add_restriction", allergens=["peanut"], diet="veg")
        assert saved["allergens"] == ["peanut"] and saved["diet"] == "veg" and saved["cart_problems"]
        assert saved["unsafe_orders"] == []
        assert "peanut" in await refused(client, "place_order", confirmation_id=old["confirmation_id"])
        assert "peanut" in await refused(client, "add_to_cart", dish_id="D0010")
        assert "stricter" in await refused(client, "add_restriction", diet="nonveg")
        assert (await ok(client, "add_restriction"))["allergens"] == ["peanut"]
    with_client(server, new_token(), action)


def test_all_tools_have_typed_inputs_and_outputs(server, new_token):
    async def action(client):
        return (await client.list_tools()).tools
    tools = {t.name: t for t in with_client(server, new_token(), action)}
    assert set(tools) == TOOLS
    for tool in tools.values():
        assert tool.description
        assert tool.output_schema["properties"]
    assert tools["add_to_cart"].input_schema["required"] == ["dish_id"]
    assert tools["add_to_cart"].input_schema["properties"]["quantity"]["maximum"] == 50
    assert set(tools["place_order"].input_schema["properties"]) == {"confirmation_id"}  # no address, no "force"


@pytest.mark.parametrize("headers", [
    {}, {"Authorization": "Bearer made-up"}, {"Authorization": "Bearer"}, {"Authorization": "Basic abc"}])
def test_no_token_or_bad_token_is_401(server, headers):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "view_cart", "arguments": {}}}
    response = httpx2.post(server + "/mcp", json=body,
                           headers={"Accept": "application/json, text/event-stream", **headers})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith("Bearer")


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer made-up"}])
def test_the_sdk_client_cannot_connect_without_a_good_token(server, headers):
    statuses = []  # the SDK's own error does not mention 401, so watch the HTTP answers

    async def remember(response):
        statuses.append(response.status_code)

    async def go():
        async with httpx2.AsyncClient(headers=headers, event_hooks={"response": [remember]}) as http:
            async with Client(streamable_http_client(server + "/mcp", http_client=http)) as client:
                await client.call_tool("view_cart", {})
    with pytest.raises(ExceptionGroup):
        asyncio.run(go())
    assert set(statuses) == {401}


def test_older_clients_work_too(server, new_token):
    """Older clients start with an "initialize" message. The newest ones skip it."""
    async def go():
        async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {new_token()}"}) as http:
            transport = streamable_http_client(server + "/mcp", http_client=http)
            async with Client(transport, mode="legacy") as client:
                return await ok(client, "add_to_cart", dish_id="D0001")
    assert asyncio.run(go())["total"] == 343


def test_a_web_page_from_elsewhere_is_refused(server, new_token):
    response = httpx2.post(server + "/mcp", json={}, headers={
        "Authorization": f"Bearer {new_token()}", "Origin": "https://evil.example",
        "Accept": "application/json, text/event-stream"})
    assert response.status_code == 403


def test_the_whole_flow(server, new_token):
    async def action(client):
        found = await ok(client, "search_restaurants", dish="masala dosa", max_price=400)
        assert "R001" in [r["id"] for r in found["restaurants"]]
        menu = await ok(client, "get_menu", restaurant_id="R001")
        assert len(menu["dishes"]) == 25 + 3 and "description" not in menu["restaurant"]
        await ok(client, "add_to_cart", dish_id="D0001")
        assert (await ok(client, "view_cart"))["total"] == 343
        preview = await ok(client, "preview_order")
        placed = await ok(client, "place_order", confirmation_id=preview["confirmation_id"])
        assert placed["placed"] is True
        order_id = placed["order"]["id"]
        assert (await ok(client, "track_order", order_id=order_id))["status"] == "PLACED"
        assert (await ok(client, "cancel_order", order_id=order_id))["status"] == "CANCELLED"
        assert "already cancelled" in await refused(client, "cancel_order", order_id=order_id)
        assert "already used" in await refused(client, "place_order", confirmation_id=preview["confirmation_id"])
    with_client(server, new_token("veg"), action)


def test_refusals_reach_the_assistant_with_the_reason(server, new_token):
    async def action(client):
        assert "non-veg" in await refused(client, "add_to_cart", dish_id="D0002")
        assert "nuts" in await refused(client, "add_to_cart", dish_id="D0003")
        assert "No dish" in await refused(client, "add_to_cart", dish_id="Rava Upma")
        assert "quantity" in await refused(client, "add_to_cart", dish_id="D0001", quantity=0)
        assert "No restaurant" in await refused(client, "get_menu", restaurant_id="R999")
        assert "empty" in await refused(client, "preview_order")
        assert "Unknown confirmation" in await refused(client, "place_order", confirmation_id="yes")
        assert (await ok(client, "view_cart"))["items"] == []
    with_client(server, new_token("veg", ["nuts"]), action)


def test_an_assistant_learns_the_usual_budget_before_it_chooses(server, new_token):
    """It cannot see the profile. Before, the first word about the budget came with the preview."""
    async def action(client):
        assert (await ok(client, "search_restaurants", cuisine="South Indian"))["usual_budget"] == 300
        nothing = await ok(client, "search_restaurants", dish="pizza")
        assert nothing["restaurants"] == [] and nothing["usual_budget"] == 300
        await ok(client, "add_to_cart", dish_id="D0001")
        preview = await ok(client, "preview_order")
        assert preview["budget_warning"] == "This costs ₹343, above your usual budget of ₹300."
        assert preview["confirmation_id"]  # a warning and no refusal: the user decides
    with_client(server, new_token(budget=300), action)


def test_above_2000_needs_a_second_id(server, new_token):
    async def action(client):
        await ok(client, "add_to_cart", dish_id="D0001", quantity=6)
        assert "2,058" in await refused(client, "preview_order", max_total=2000)
        first = (await ok(client, "preview_order"))["confirmation_id"]
        asked = await ok(client, "place_order", confirmation_id=first)
        assert asked["placed"] is False and asked["order"] is None
        assert (await ok(client, "place_order", confirmation_id=asked["confirmation_id"]))["placed"] is True
    with_client(server, new_token(), action)


def test_users_cannot_reach_each_other(server, new_token):
    async def mine(client):
        await ok(client, "add_to_cart", dish_id="D0001")
        confirmation = (await ok(client, "preview_order"))["confirmation_id"]
        order = (await ok(client, "place_order", confirmation_id=confirmation))["order"]["id"]
        await ok(client, "add_to_cart", dish_id="D0001")
        return order, (await ok(client, "preview_order"))["confirmation_id"]
    order, confirmation = with_client(server, new_token(), mine)

    async def theirs(client):
        assert (await ok(client, "view_cart"))["items"] == []
        assert "no order" in await refused(client, "track_order", order_id=order)
        assert "no order" in await refused(client, "cancel_order", order_id=order)
        await ok(client, "add_to_cart", dish_id="D0001")
        assert "Unknown" in await refused(client, "place_order", confirmation_id=confirmation)
    with_client(server, new_token(), theirs)


def test_update_cart_sets_the_quantity_and_zero_removes(server, new_token):
    async def story(client):
        await ok(client, "add_to_cart", dish_id="D0001", quantity=3)
        assert (await ok(client, "update_cart", dish_id="D0001", quantity=2))["items"][0]["quantity"] == 2
        assert (await ok(client, "update_cart", dish_id="D0001", quantity=0))["items"] == []
        await refused(client, "update_cart", dish_id="D0001", quantity=1)  # it only changes what is there
        await refused(client, "update_cart", dish_id="D0001", quantity=-1)
    with_client(server, new_token(), story)


def test_spice_filters(server, new_token):
    async def story(client):
        tools = {t.name: t.input_schema["properties"] for t in (await client.list_tools()).tools}
        for name in ("search_restaurants", "get_menu"):
            assert {"spice_min", "spice_max"} <= tools[name].keys()
        found = await ok(client, "search_restaurants", spice_min=4)
        assert all(d["spice_level"] >= 4 for r in found["restaurants"] for d in r["dishes"])
        menu = await ok(client, "get_menu", restaurant_id="R001", spice_max=1)
        assert all(d["spice_level"] <= 1 for d in menu["dishes"])
        await refused(client, "search_restaurants", spice_min=9)
        cart = await ok(client, "add_to_cart", dish_id="D0001")
        assert cart["items"][0]["spice_level"] == 4
    with_client(server, new_token(), story)
