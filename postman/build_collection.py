"""Generates inventory_api.postman_collection.json (run: python postman/build_collection.py)."""
import json

def req(name, method, path, body=None, auth=True, tests=None, form=None):
    r = {"method": method, "header": [], "url": {"raw": "{{baseUrl}}" + path,
         "host": ["{{baseUrl}}"], "path": [p for p in path.split("?")[0].split("/") if p]}}
    if "?" in path:
        r["url"]["query"] = [dict(zip(("key", "value"), kv.split("="))) for kv in path.split("?")[1].split("&")]
    if body is not None:
        r["header"].append({"key": "Content-Type", "value": "application/json"})
        r["body"] = {"mode": "raw", "raw": json.dumps(body, indent=2)}
    if form is not None:
        r["body"] = {"mode": "urlencoded", "urlencoded": [{"key": k, "value": v} for k, v in form.items()]}
    if auth:
        r["auth"] = {"type": "bearer", "bearer": [{"key": "token", "value": "{{token}}", "type": "string"}]}
    else:
        r["auth"] = {"type": "noauth"}
    item = {"name": name, "request": r}
    if tests:
        item["event"] = [{"listen": "test", "script": {"type": "text/javascript", "exec": tests}}]
    return item

status = lambda code: [f'pm.test("Status is {code}", () => pm.response.to_have_status({code}));']

collection = {
    "info": {"name": "Inventory Management API",
             "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
    "variable": [{"key": "baseUrl", "value": "http://localhost:8000"},
                 {"key": "token", "value": ""}, {"key": "productId", "value": ""},
                 {"key": "orderId", "value": ""}],
    "item": [
        {"name": "Auth", "item": [
            req("Register", "POST", "/auth/register",
                {"username": "kaif", "email": "kaif@example.com", "password": "StrongPass123"},
                auth=False, tests=status(201)),
            req("Login (saves token)", "POST", "/auth/login", auth=False,
                form={"username": "kaif", "password": "StrongPass123"},
                tests=status(200) + ['pm.collectionVariables.set("token", pm.response.json().access_token);']),
            req("Current user", "GET", "/auth/me", tests=status(200)),
        ]},
        {"name": "Products & Stock", "item": [
            req("Create product (saves id)", "POST", "/products",
                {"sku": "LAP-001", "name": "Dell Inspiron Laptop", "description": "15 inch, 16GB RAM",
                 "price": "54999.00", "quantity": 20, "reorder_level": 5},
                tests=status(201) + ['pm.collectionVariables.set("productId", pm.response.json().id);']),
            req("List products", "GET", "/products?q=lap&skip=0&limit=20", tests=status(200)),
            req("Low-stock products", "GET", "/products/low-stock", tests=status(200)),
            req("Get product", "GET", "/products/{{productId}}", tests=status(200)),
            req("Update product", "PATCH", "/products/{{productId}}", {"price": "52999.00"}, tests=status(200)),
            req("Add stock", "POST", "/products/{{productId}}/stock",
                {"change": 10, "reason": "Supplier delivery"}, tests=status(200)),
            req("Stock history", "GET", "/products/{{productId}}/stock-history", tests=status(200)),
        ]},
        {"name": "Orders", "item": [
            req("Create order (saves id)", "POST", "/orders",
                {"items": [{"product_id": "{{productId}}", "quantity": 2}]},
                tests=status(201) + ['pm.collectionVariables.set("orderId", pm.response.json().id);']),
            req("List my orders", "GET", "/orders", tests=status(200)),
            req("Get order", "GET", "/orders/{{orderId}}", tests=status(200)),
            req("Cancel order", "POST", "/orders/{{orderId}}/cancel", tests=status(200)),
        ]},
        {"name": "Negative tests", "item": [
            req("No token -> 401", "GET", "/products", auth=False, tests=status(401)),
            req("Invalid product -> 422", "POST", "/products",
                {"sku": "X", "name": "Bad", "price": "-1"}, tests=status(422)),
            req("Oversell -> 400", "POST", "/orders",
                {"items": [{"product_id": "{{productId}}", "quantity": 99999}]}, tests=status(400)),
        ]},
    ],
}
# Postman sends {{productId}} inside JSON as a string; fix numeric fields so FastAPI validation passes
for folder in collection["item"]:
    for it in folder["item"]:
        raw = it["request"].get("body", {}).get("raw")
        if raw:
            it["request"]["body"]["raw"] = raw.replace('"{{productId}}"', "{{productId}}")

with open("postman/inventory_api.postman_collection.json", "w") as f:
    json.dump(collection, f, indent=2)
print("written")
