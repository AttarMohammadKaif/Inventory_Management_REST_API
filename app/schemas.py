from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import OrderStatus


# ---------- Auth / Users ----------
class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    email: EmailStr
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------- Products ----------
class ProductBase(BaseModel):
    sku: str = Field(min_length=1, max_length=50, examples=["LAP-001"])
    name: str = Field(min_length=1, max_length=150, examples=["Dell Inspiron Laptop"])
    description: str | None = None
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2, examples=["54999.00"])
    reorder_level: int = Field(default=10, ge=0)

    @field_validator("sku")
    @classmethod
    def normalise_sku(cls, v: str) -> str:
        return v.strip().upper()


class ProductCreate(ProductBase):
    quantity: int = Field(default=0, ge=0, description="Initial stock level")


class ProductUpdate(BaseModel):
    """Partial update. Stock is changed via /products/{id}/stock so it stays auditable."""

    sku: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None
    price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    reorder_level: int | None = Field(default=None, ge=0)

    @field_validator("sku")
    @classmethod
    def normalise_sku(cls, v: str | None) -> str | None:
        return v.strip().upper() if v else v


class ProductOut(ProductBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    quantity: int
    created_at: datetime
    updated_at: datetime


# ---------- Stock ----------
class StockAdjust(BaseModel):
    change: int = Field(description="Positive to add stock, negative to remove", examples=[25])
    reason: str = Field(min_length=3, max_length=255, examples=["Supplier delivery"])

    @field_validator("change")
    @classmethod
    def non_zero(cls, v: int) -> int:
        if v == 0:
            raise ValueError("change must not be zero")
        return v


class StockMovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_id: int
    change: int
    reason: str
    created_at: datetime


# ---------- Orders ----------
class OrderItemIn(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=10_000)


class OrderCreate(BaseModel):
    items: list[OrderItemIn] = Field(min_length=1)


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_id: int
    quantity: int
    unit_price: Decimal


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: OrderStatus
    total_amount: Decimal
    created_at: datetime
    items: list[OrderItemOut]
