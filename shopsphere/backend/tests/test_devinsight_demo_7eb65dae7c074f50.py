from unittest.mock import Mock

def test_reported_problem(client, auth_headers, seed_products, monkeypatch):
    product = seed_products[0]
    item = {"product_id": product.id, "quantity": 2}
    added = client.post("/api/cart/items", headers=auth_headers, json=item)
    assert added.is_success
    monkeypatch.setattr("app.services.order_service.random", Mock(random=lambda: 0.1))
    response = client.post("/api/orders", headers=auth_headers, json={
        "shipping": {"name": "Demo", "email": "demo@example.com", "address": "123 Demo Street",
                     "city": "Test City", "zip_code": "12345", "country": "US"},
        "payment_method": "mock_card", "card_last_four": "4242"})
    assert response.status_code == 201
    order = response.json()
    assert order["status"] == "confirmed", "demo mismatch - payment"
