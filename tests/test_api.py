def make_product(client, headers, sku="LAP-001", qty=10, price="50000.00", reorder=5):
    res = client.post(
        "/products",
        json={"sku": sku, "name": "Laptop", "price": price, "quantity": qty, "reorder_level": reorder},
        headers=headers,
    )
    assert res.status_code == 201, res.text
    return res.json()


# ---------- Auth ----------
def test_register_login_and_me(client, auth_headers):
    res = client.get("/auth/me", headers=auth_headers)
    assert res.status_code == 200
    assert res.json()["username"] == "kaif"


def test_duplicate_registration_rejected(client, auth_headers):
    res = client.post(
        "/auth/register",
        json={"username": "kaif", "email": "other@example.com", "password": "StrongPass123"},
    )
    assert res.status_code == 409


def test_wrong_password_rejected(client, auth_headers):
    res = client.post("/auth/login", data={"username": "kaif", "password": "nope-nope"})
    assert res.status_code == 401


def test_protected_routes_require_token(client):
    assert client.get("/products").status_code == 401
    assert client.get("/orders").status_code == 401
    assert client.get("/products", headers={"Authorization": "Bearer garbage"}).status_code == 401


# ---------- Products ----------
def test_product_crud(client, auth_headers):
    p = make_product(client, auth_headers, sku="  lap-001 ")
    assert p["sku"] == "LAP-001"  # normalised

    assert client.get(f"/products/{p['id']}", headers=auth_headers).json()["quantity"] == 10

    res = client.patch(f"/products/{p['id']}", json={"price": "45000.50"}, headers=auth_headers)
    assert res.status_code == 200 and res.json()["price"] == "45000.50"

    assert client.delete(f"/products/{p['id']}", headers=auth_headers).status_code == 204
    assert client.get(f"/products/{p['id']}", headers=auth_headers).status_code == 404


def test_duplicate_sku_and_validation(client, auth_headers):
    make_product(client, auth_headers)
    dup = client.post(
        "/products", json={"sku": "LAP-001", "name": "X", "price": "1.00"}, headers=auth_headers
    )
    assert dup.status_code == 409
    bad = client.post(
        "/products", json={"sku": "A", "name": "X", "price": "-5"}, headers=auth_headers
    )
    assert bad.status_code == 422


def test_search_and_low_stock(client, auth_headers):
    make_product(client, auth_headers, sku="LAP-001", qty=3, reorder=5)
    make_product(client, auth_headers, sku="MOU-001", qty=100, reorder=5)
    assert len(client.get("/products?q=lap", headers=auth_headers).json()) == 1
    low = client.get("/products/low-stock", headers=auth_headers).json()
    assert [p["sku"] for p in low] == ["LAP-001"]


# ---------- Stock ----------
def test_stock_adjustment_and_history(client, auth_headers):
    p = make_product(client, auth_headers, qty=10)
    res = client.post(
        f"/products/{p['id']}/stock", json={"change": 15, "reason": "Delivery"}, headers=auth_headers
    )
    assert res.json()["quantity"] == 25
    too_much = client.post(
        f"/products/{p['id']}/stock", json={"change": -100, "reason": "Oops"}, headers=auth_headers
    )
    assert too_much.status_code == 400
    history = client.get(f"/products/{p['id']}/stock-history", headers=auth_headers).json()
    assert [m["change"] for m in history] == [15, 10]


# ---------- Orders ----------
def test_order_deducts_stock_and_cancel_restores_it(client, auth_headers):
    p = make_product(client, auth_headers, qty=10, price="100.00")
    res = client.post(
        "/orders", json={"items": [{"product_id": p["id"], "quantity": 4}]}, headers=auth_headers
    )
    assert res.status_code == 201
    order = res.json()
    assert order["total_amount"] == "400.00" and order["status"] == "confirmed"
    assert client.get(f"/products/{p['id']}", headers=auth_headers).json()["quantity"] == 6

    cancelled = client.post(f"/orders/{order['id']}/cancel", headers=auth_headers)
    assert cancelled.json()["status"] == "cancelled"
    assert client.get(f"/products/{p['id']}", headers=auth_headers).json()["quantity"] == 10
    assert client.post(f"/orders/{order['id']}/cancel", headers=auth_headers).status_code == 409


def test_order_rejected_when_stock_insufficient(client, auth_headers):
    p = make_product(client, auth_headers, qty=2)
    res = client.post(
        "/orders", json={"items": [{"product_id": p["id"], "quantity": 5}]}, headers=auth_headers
    )
    assert res.status_code == 400
    assert client.get(f"/products/{p['id']}", headers=auth_headers).json()["quantity"] == 2


def test_order_unknown_product_and_empty_items(client, auth_headers):
    res = client.post(
        "/orders", json={"items": [{"product_id": 999, "quantity": 1}]}, headers=auth_headers
    )
    assert res.status_code == 404
    assert client.post("/orders", json={"items": []}, headers=auth_headers).status_code == 422


def test_cannot_delete_product_with_orders(client, auth_headers):
    p = make_product(client, auth_headers)
    client.post(
        "/orders", json={"items": [{"product_id": p["id"], "quantity": 1}]}, headers=auth_headers
    )
    assert client.delete(f"/products/{p['id']}", headers=auth_headers).status_code == 409
