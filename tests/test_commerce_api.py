"""Tests for Twiggy Commerce REST API, auth, eval token contract, filters, ETA, cart, orders, and simulator."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_headers
from twiggy import core
from twiggy.db import get_connection


def test_eval_token_exact_contract(client: TestClient) -> None:
    resp = client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": ["peanut", "dairy"], "city": "Mumbai", "budget": 600},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert list(data.keys()) == ["token"]
    assert data["token"].startswith("tg_")

    profile = client.get("/api/profile", headers=auth_headers(data["token"]))
    assert profile.status_code == 200
    p = profile.json()
    assert p["diet"] == "jain"
    assert p["allergens"] == ["dairy", "peanut"]
    assert p["city"] == "Mumbai"
    assert p["budget"] == 600.0


def test_signup_login_profile_update(client: TestClient) -> None:
    signup = client.post(
        "/api/signup",
        json={
            "email": "ananya@example.com",
            "password": "StrongPassword123",
            "name": "Ananya",
            "address": "Indiranagar 100ft Rd",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["peanut"],
            "budget": 450,
        },
    )
    assert signup.status_code == 201
    token = signup.json()["token"]

    bad_login = client.post("/api/login", json={"email": "ananya@example.com", "password": "wrong"})
    assert bad_login.status_code == 401

    good_login = client.post("/api/login", json={"email": "ananya@example.com", "password": "StrongPassword123"})
    assert good_login.status_code == 200
    assert good_login.json()["user"]["email"] == "ananya@example.com"

    upd = client.put(
        "/api/profile",
        headers=auth_headers(token),
        json={"diet": "jain", "allergens": ["peanut", "gluten"], "budget": 700},
    )
    assert upd.status_code == 200
    assert upd.json()["diet"] == "jain"
    assert upd.json()["budget"] == 700.0
    assert upd.json()["allergens"] == ["gluten", "peanut"]


def test_search_filters_and_eta(client: TestClient) -> None:
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 400},
    ).json()["token"]

    resp = client.get(
        "/api/restaurants",
        headers=auth_headers(tok),
        params={"city": "Bengaluru", "max_price": 300, "min_spice": 3, "min_rating": 3.5},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_restaurants"] >= 1
    for rest in body["restaurants"]:
        assert rest["city"] == "Bengaluru"
        assert rest["is_open"] is True
        assert rest["rating"] >= 3.5
        assert rest["distance_km"] is not None
        assert rest["travel_minutes"] is not None
        for dish in rest["matching_dishes"]:
            assert dish["veg_type"] == "veg"
            assert "peanut" not in dish["allergens"]
            assert dish["price"] <= 300
            assert dish["spice_level"] >= 3
            assert dish["eta_minutes"] == dish["prep_minutes"] + dish["travel_minutes"]


def test_cart_order_lifecycle_and_cancellation(client: TestClient, temp_db: str) -> None:
    tok = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 2000},
    ).json()["token"]
    hdr = auth_headers(tok)

    # Add D0001 from open restaurant R001
    add = client.post("/api/cart/items", headers=hdr, json={"dish_id": "D0001", "quantity": 1})
    assert add.status_code == 200
    assert add.json()["item_count"] == 1
    server_unit_price = add.json()["items"][0]["unit_price"]

    # Update quantity to 2
    upd = client.put("/api/cart/items/D0001", headers=hdr, json={"quantity": 2})
    assert upd.status_code == 200
    assert upd.json()["subtotal"] == round(server_unit_price * 2, 2)

    # Preview order
    prev = client.post("/api/orders/preview", headers=hdr)
    assert prev.status_code == 200
    cid = prev.json()["confirmation_id"]
    assert cid.startswith("cfm_")

    # Place order
    placed = client.post("/api/orders", headers=hdr, json={"confirmation_id": cid})
    assert placed.status_code == 201
    order_id = placed.json()["id"]
    assert placed.json()["status"] == "PLACED"
    assert placed.json()["can_cancel"] is True

    # Cart cleared after ordering
    cart_after = client.get("/api/cart", headers=hdr).json()
    assert cart_after["item_count"] == 0

    # Cancel allowed while PLACED
    cancelled = client.post(f"/api/orders/{order_id}/cancel", headers=hdr, json={"reason": "Changed mind"})
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    # Place a second order and advance lifecycle past ACCEPTED -> PREPARING; cancellation blocked
    client.post("/api/cart/items", headers=hdr, json={"dish_id": "D0001", "quantity": 1})
    cid2 = client.post("/api/orders/preview", headers=hdr).json()["confirmation_id"]
    order2_id = client.post("/api/orders", headers=hdr, json={"confirmation_id": cid2}).json()["id"]

    core.advance_order_status(order2_id, db_path=temp_db)  # ACCEPTED
    core.advance_order_status(order2_id, db_path=temp_db)  # PREPARING
    blocked_cancel = client.post(f"/api/orders/{order2_id}/cancel", headers=hdr)
    assert blocked_cancel.status_code == 409

    core.advance_order_status(order2_id, db_path=temp_db)  # OUT_FOR_DELIVERY
    delivered = core.advance_order_status(order2_id, db_path=temp_db)  # DELIVERED
    assert delivered.status == "DELIVERED"


def test_closed_restaurant_cannot_take_orders(client: TestClient, temp_db: str) -> None:
    tok = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
    ).json()["token"]
    with get_connection(temp_db) as conn:
        closed_dish = conn.execute(
            "SELECT d.id FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id WHERE r.is_open = 0 LIMIT 1"
        ).fetchone()["id"]
    resp = client.post("/api/cart/items", headers=auth_headers(tok), json={"dish_id": closed_dish, "quantity": 1})
    assert resp.status_code == 409
    assert resp.json()["code"] == "restaurant_closed"
