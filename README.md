# Inventory Management REST API

**Python · FastAPI · SQLAlchemy · MySQL**

A RESTful API to manage products, stock levels and orders. Features JWT authentication, Pydantic request/response validation, transactional order processing (no overselling), a stock-movement audit trail, and auto-generated Swagger/OpenAPI docs.

## Features

- **JWT auth**: register, login (OAuth2 password flow), protected routes, bcrypt-hashed passwords
- **Products**: full CRUD, search by name/SKU, pagination, low-stock report
- **Stock**: add/remove stock with a reason; every change is logged in `stock_movements`
- **Orders**: create (validates and deducts stock atomically with row locking), list, view, cancel (restores stock)
- **Validation**: Pydantic v2 models (price > 0, quantity >= 0, SKU normalisation, email format, etc.)
- **Docs**: Swagger UI at `/docs`, ReDoc at `/redoc`, plus a Postman collection with test scripts

## Project structure

```
app/
  main.py         # FastAPI app, router registration
  config.py       # settings from .env
  database.py     # engine, session, get_db dependency
  models.py       # SQLAlchemy ORM models
  schemas.py      # Pydantic request/response models
  security.py     # password hashing + JWT helpers
  deps.py         # get_current_user dependency
  routers/        # auth.py, products.py, orders.py
tests/            # pytest suite (runs on in-memory SQLite)
postman/          # importable Postman collection
```

## Database schema

`users` 1—N `orders` 1—N `order_items` N—1 `products` 1—N `stock_movements`

## Quick start (Docker, easiest)

```bash
docker compose up --build
```
Open http://localhost:8000/docs

## Local setup (without Docker)

1. Install Python 3.10+ and MySQL 8.
2. Create the database and user:
   ```sql
   CREATE DATABASE inventory_db;
   CREATE USER 'inventory_user'@'localhost' IDENTIFIED BY 'inventory_pass';
   GRANT ALL PRIVILEGES ON inventory_db.* TO 'inventory_user'@'localhost';
   ```
3. Install and configure:
   ```bash
   python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   cp .env.example .env                                   # edit DATABASE_URL / SECRET_KEY
   ```
4. Run (tables are created automatically on startup):
   ```bash
   uvicorn app.main:app --reload
   ```
5. Open http://127.0.0.1:8000/docs, register, log in, click **Authorize**.

## Endpoints

| Method | Path | Description |
|---|---|---|
| POST | `/auth/register` | Create account |
| POST | `/auth/login` | Get JWT access token |
| GET | `/auth/me` | Current user |
| POST | `/products` | Create product (initial stock optional) |
| GET | `/products?q=&skip=&limit=` | List / search / paginate |
| GET | `/products/low-stock` | Quantity at or below reorder level |
| GET / PATCH / DELETE | `/products/{id}` | Read / update / delete |
| POST | `/products/{id}/stock` | Adjust stock (+/-) with reason |
| GET | `/products/{id}/stock-history` | Audit trail |
| POST | `/orders` | Place order (deducts stock) |
| GET | `/orders`, `/orders/{id}` | Your orders |
| POST | `/orders/{id}/cancel` | Cancel and restock |

## Example (curl)

```bash
curl -X POST localhost:8000/auth/register -H "Content-Type: application/json" \
  -d '{"username":"kaif","email":"kaif@example.com","password":"StrongPass123"}'

TOKEN=$(curl -s -X POST localhost:8000/auth/login -d "username=kaif&password=StrongPass123" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl -X POST localhost:8000/products -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"sku":"LAP-001","name":"Laptop","price":"54999.00","quantity":20,"reorder_level":5}'

curl -X POST localhost:8000/orders -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"items":[{"product_id":1,"quantity":2}]}'
```
# This is not required #

## Testing

- **Automated**: `pytest -v` (12 tests covering auth, validation, CRUD, stock, ordering, cancellation, oversell protection)
- **Postman**: import `postman/inventory_api.postman_collection.json`, then run the collection in order (Register → Login saves the token automatically). It includes assertions and negative tests (401, 422, 400).
- **Swagger UI**: `/docs`

## Design decisions (good interview talking points)

- **Transactional orders**: stock check, deduction, order creation and audit log happen in one DB transaction; products are locked with `SELECT ... FOR UPDATE` in id order to prevent overselling and deadlocks.
- **Price snapshot**: `order_items.unit_price` stores the price at purchase time so later price edits don't change history.
- **Audit trail**: stock is only changed through order/stock endpoints, never via PATCH, so every change has a reason.
- **Security**: bcrypt password hashing, JWT with expiry, secrets from environment variables, users can only see their own orders.
- **Next steps**: Alembic migrations, role-based access (admin vs staff), refresh tokens, Docker CI pipeline.
