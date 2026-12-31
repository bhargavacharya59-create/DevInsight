"""Tests for order creation and retrieval."""
from unittest.mock import Mock

import pytest

ORDER_PAYLOAD = {
    "shipping": {
        "name": "Test User",
        "email": "test@example.com",
        "address": "123 Test St",
        "city": "Test City",
        "zip_code": "12345",
        "country": "US",
    },
    "payment_method": "mock_card",
    "card_last_four": "4242",
}


def _seed_cart(client, headers, seed_products):
    client.post("/api/cart/items", headers=headers, json={
        "product_id": seed_products[0].id, "quantity": 1
    })


def test_create_order_empty_cart(client, auth_headers):
    resp = client.post("/api/orders", headers=auth_headers, json=ORDER_PAYLOAD)
    assert resp.status_code == 400


def test_create_order_success(client, auth_headers, seed_products, monkeypatch):
    monkeypatch.setattr("app.services.order_service.random", Mock(random=lambda: 0.1))
    _seed_cart(client, auth_headers, seed_products)
    resp = client.post("/api/orders", headers=auth_headers, json=ORDER_PAYLOAD)
    assert resp.status_code == 201
    data = resp.json()
    assert data["order_number"].startswith("ORD-")
    assert data["status"] == "confirmed"
    assert "payment" in data
    assert len(data["items"]) == 1


@pytest.mark.parametrize("timeout", [False, True], ids=["declined", "gateway-timeout"])
def test_failed_payment_preserves_cart_and_stock_until_retry(
    client, auth_headers, seed_products, db, monkeypatch, timeout
):
    monkeypatch.setattr("app.services.order_service.random", Mock(random=lambda: 0.99))
    monkeypatch.setattr(
        "app.services.failure_simulator.FailureSimulator.should_fail",
        lambda service: timeout and service == "payment",
    )
    for product, quantity in zip(seed_products, (2, 3)):
        result = client.post("/api/cart/items", headers=auth_headers, json={
            "product_id": product.id, "quantity": quantity,
        })
        assert result.is_success
    before = client.get("/api/cart", headers=auth_headers).json()
    assert before["item_count"] == 5
    stock = [p.stock_quantity for p in seed_products]

    failed = client.post("/api/orders", headers=auth_headers, json=ORDER_PAYLOAD)
    assert failed.status_code == 201
    assert failed.json()["status"] == "cancelled"
    assert failed.json()["payment"]["status"] == "failed"
    db.expire_all()
    assert [p.stock_quantity for p in seed_products] == stock
    assert client.get("/api/cart", headers=auth_headers).json() == before

    timeout = False
    monkeypatch.setattr("app.services.order_service.random", Mock(random=lambda: 0.1))
    retry = client.post("/api/orders", headers=auth_headers, json=ORDER_PAYLOAD)
    assert retry.status_code == 201
    assert retry.json()["status"] == "confirmed"
    assert retry.json()["payment"]["status"] == "completed"
    db.expire_all()
    assert [p.stock_quantity for p in seed_products] == [stock[0] - 2, stock[1] - 3]
    assert client.get("/api/cart", headers=auth_headers).json()["item_count"] == 0


def test_list_orders(client, auth_headers, seed_products):
    _seed_cart(client, auth_headers, seed_products)
    client.post("/api/orders", headers=auth_headers, json=ORDER_PAYLOAD)
    resp = client.get("/api/orders", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
    assert len(data["items"]) >= 1


def test_get_order_by_id(client, auth_headers, seed_products):
    _seed_cart(client, auth_headers, seed_products)
    create_resp = client.post("/api/orders", headers=auth_headers, json=ORDER_PAYLOAD)
    order_id = create_resp.json()["id"]

    resp = client.get(f"/api/orders/{order_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["id"] == order_id


def test_get_order_unauthorized(client, auth_headers, seed_products):
    _seed_cart(client, auth_headers, seed_products)
    create_resp = client.post("/api/orders", headers=auth_headers, json=ORDER_PAYLOAD)
    order_id = create_resp.json()["id"]

    # Another user should not access this order
    other_resp = client.post("/api/auth/register", json={
        "email": "other@example.com", "full_name": "Other", "password": "password123"
    })
    other_token = other_resp.json()["access_token"]
    other_headers = {"Authorization": f"Bearer {other_token}"}

    resp = client.get(f"/api/orders/{order_id}", headers=other_headers)
    assert resp.status_code == 404


def test_orders_unauthenticated(client):
    resp = client.get("/api/orders")
    assert resp.status_code in (401, 403)
