from unittest.mock import Mock

def test_reported_problem(client, auth_headers, seed_products, monkeypatch):
    product = seed_products[0]
    item = {"product_id": product.id, "quantity": 2}
    added = client.post("/api/cart/items", headers=auth_headers, json=item)
    assert added.is_success
    item["quantity"] = 3
    again = client.post("/api/cart/items", headers=auth_headers, json=item)
    assert again.is_success
    assert client.get("/api/cart", headers=auth_headers).json()["item_count"] == 5, "demo mismatch - cart"
