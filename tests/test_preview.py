"""D0001 costs Rs 343 and D0002 (chicken) Rs 286. Both are from R001 in Bengaluru."""
from datetime import datetime


def preview(client, headers, **body):
    return client.post("/api/orders/preview", headers=headers, json=body)


def add(client, headers, dish_id="D0001", quantity=1):
    assert client.post("/api/cart/items", headers=headers,
                       json={"dish_id": dish_id, "quantity": quantity}).status_code == 200


def test_preview_shows_total_eta_and_a_ten_minute_id(client, login, clock):
    me = login()
    add(client, me)
    shown = preview(client, me).json()
    assert shown["cart"]["total"] == 343
    assert shown["cart"]["eta_minutes"] > 10
    assert shown["cart"]["problems"] == []
    assert len(shown["confirmation_id"]) > 30
    assert datetime.fromisoformat(shown["expires_at"]).timestamp() == clock.time + 600


def test_empty_cart_and_no_login(client, login):
    assert preview(client, login()).status_code == 409
    assert client.post("/api/orders/preview", json={}).status_code == 401


def test_budget_only_warns(client, login):
    me = login()  # the default budget is Rs 500
    add(client, me)
    assert preview(client, me).json()["budget_warning"] is None
    add(client, me)
    shown = preview(client, me).json()
    assert "500" in shown["budget_warning"]
    assert shown["confirmation_id"]


def test_max_total_refuses_only_when_over(client, login):
    me = login()
    add(client, me)
    refused = preview(client, me, max_total=342)
    assert refused.status_code == 409 and "343" in refused.json()["detail"]
    assert preview(client, me, max_total=343).status_code == 200
    assert preview(client, me, max_total=0).status_code == 422


def test_second_confirmation_is_announced_above_2000(client, login):
    me = login()
    add(client, me, quantity=5)  # 1715
    assert preview(client, me).json()["needs_second_confirmation"] is False
    add(client, me)  # 2058
    assert preview(client, me).json()["needs_second_confirmation"] is True


def test_a_cart_with_problems_gets_no_confirmation_id(client, login):
    me = login("nonveg")
    add(client, me, "D0002")
    client.put("/api/me", headers=me, json={"diet": "veg", "city": "Bengaluru"})
    shown = preview(client, me).json()
    assert shown["cart"]["problems"] and shown["confirmation_id"] is None

    far = login(city="Mumbai")
    add(client, far)
    assert preview(client, far).json()["confirmation_id"] is None
