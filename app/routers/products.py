from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.deps import get_current_user
from app.models import OrderItem, Product, StockMovement, User

router = APIRouter(
    prefix="/products", tags=["Products & Stock"], dependencies=[Depends(get_current_user)]
)


def _get_or_404(db: Session, product_id: int, lock: bool = False) -> Product:
    product = db.get(Product, product_id, with_for_update=lock)
    if not product:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


@router.post("", response_model=schemas.ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: schemas.ProductCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if db.scalar(select(Product).where(Product.sku == payload.sku)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"SKU '{payload.sku}' already exists")
    product = Product(**payload.model_dump())
    db.add(product)
    db.flush()
    if product.quantity > 0:
        db.add(
            StockMovement(
                product_id=product.id, user_id=user.id, change=product.quantity,
                reason="Initial stock",
            )
        )
    db.commit()
    db.refresh(product)
    return product


@router.get("", response_model=list[schemas.ProductOut])
def list_products(
    q: str | None = Query(default=None, description="Search by name or SKU"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(Product)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Product.name.ilike(like), Product.sku.ilike(like)))
    stmt = stmt.order_by(Product.id).offset(skip).limit(limit)
    return db.scalars(stmt).all()


# NOTE: must be declared before "/{product_id}" so "low-stock" isn't parsed as an id.
@router.get("/low-stock", response_model=list[schemas.ProductOut])
def low_stock(db: Session = Depends(get_db)):
    """Products whose quantity is at or below their reorder level."""
    stmt = select(Product).where(Product.quantity <= Product.reorder_level).order_by(Product.quantity)
    return db.scalars(stmt).all()


@router.get("/{product_id}", response_model=schemas.ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, product_id)


@router.patch("/{product_id}", response_model=schemas.ProductOut)
def update_product(product_id: int, payload: schemas.ProductUpdate, db: Session = Depends(get_db)):
    product = _get_or_404(db, product_id)
    changes = payload.model_dump(exclude_unset=True)
    new_sku = changes.get("sku")
    if new_sku and new_sku != product.sku:
        if db.scalar(select(Product).where(Product.sku == new_sku)):
            raise HTTPException(status.HTTP_409_CONFLICT, f"SKU '{new_sku}' already exists")
    for field, value in changes.items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
    return product


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int, db: Session = Depends(get_db)):
    product = _get_or_404(db, product_id)
    if db.scalar(select(OrderItem.id).where(OrderItem.product_id == product_id).limit(1)):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Product appears in existing orders and cannot be deleted"
        )
    try:
        db.query(StockMovement).filter(StockMovement.product_id == product_id).delete()
        db.delete(product)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Product is still referenced elsewhere")


@router.post("/{product_id}/stock", response_model=schemas.ProductOut)
def adjust_stock(
    product_id: int,
    payload: schemas.StockAdjust,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Add (+) or remove (-) stock. Row is locked so concurrent updates can't corrupt the count."""
    product = _get_or_404(db, product_id, lock=True)
    new_qty = product.quantity + payload.change
    if new_qty < 0:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Insufficient stock: have {product.quantity}, tried to remove {-payload.change}",
        )
    product.quantity = new_qty
    db.add(
        StockMovement(
            product_id=product.id, user_id=user.id, change=payload.change, reason=payload.reason
        )
    )
    db.commit()
    db.refresh(product)
    return product


@router.get("/{product_id}/stock-history", response_model=list[schemas.StockMovementOut])
def stock_history(product_id: int, db: Session = Depends(get_db)):
    _get_or_404(db, product_id)
    stmt = (
        select(StockMovement)
        .where(StockMovement.product_id == product_id)
        .order_by(StockMovement.id.desc())
    )
    return db.scalars(stmt).all()
