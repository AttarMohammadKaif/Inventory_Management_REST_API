from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.deps import get_current_user
from app.models import Order, OrderItem, OrderStatus, Product, StockMovement, User

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post("", response_model=schemas.OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: schemas.OrderCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Create an order atomically: validate stock, deduct it, and record movements in one transaction."""
    # Merge duplicate product lines
    wanted: dict[int, int] = {}
    for item in payload.items:
        wanted[item.product_id] = wanted.get(item.product_id, 0) + item.quantity

    # Lock rows in a consistent order (by id) to avoid deadlocks and overselling
    products = db.scalars(
        select(Product).where(Product.id.in_(wanted)).order_by(Product.id).with_for_update()
    ).all()
    found = {p.id: p for p in products}

    missing = sorted(set(wanted) - set(found))
    if missing:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Product(s) not found: {missing}")

    shortages = [
        f"{p.sku}: requested {wanted[p.id]}, available {p.quantity}"
        for p in products
        if p.quantity < wanted[p.id]
    ]
    if shortages:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"message": "Insufficient stock", "items": shortages})

    order = Order(user_id=user.id, status=OrderStatus.CONFIRMED, total_amount=Decimal("0"))
    db.add(order)
    db.flush()  # get order.id for the stock-movement reason

    total = Decimal("0")
    for pid in sorted(wanted):
        product, qty = found[pid], wanted[pid]
        product.quantity -= qty
        order.items.append(OrderItem(product_id=pid, quantity=qty, unit_price=product.price))
        db.add(
            StockMovement(
                product_id=pid, user_id=user.id, change=-qty, reason=f"Order #{order.id}"
            )
        )
        total += product.price * qty
    order.total_amount = total

    db.commit()
    db.refresh(order)
    return order


@router.get("", response_model=list[schemas.OrderOut])
def list_orders(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = (
        select(Order).where(Order.user_id == user.id).order_by(Order.id.desc()).offset(skip).limit(limit)
    )
    return db.scalars(stmt).all()


def _own_order_or_404(db: Session, order_id: int, user: User) -> Order:
    order = db.get(Order, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    return order


@router.get("/{order_id}", response_model=schemas.OrderOut)
def get_order(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _own_order_or_404(db, order_id, user)


@router.post("/{order_id}/cancel", response_model=schemas.OrderOut)
def cancel_order(
    order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Cancel an order and return its items to stock."""
    order = _own_order_or_404(db, order_id, user)
    if order.status == OrderStatus.CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Order is already cancelled")

    product_ids = sorted(i.product_id for i in order.items)
    products = {
        p.id: p
        for p in db.scalars(
            select(Product).where(Product.id.in_(product_ids)).order_by(Product.id).with_for_update()
        )
    }
    for item in order.items:
        products[item.product_id].quantity += item.quantity
        db.add(
            StockMovement(
                product_id=item.product_id, user_id=user.id, change=item.quantity,
                reason=f"Order #{order.id} cancelled",
            )
        )
    order.status = OrderStatus.CANCELLED
    db.commit()
    db.refresh(order)
    return order
