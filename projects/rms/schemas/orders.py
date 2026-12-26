from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator


class OrderItemIn(BaseModel):
    menuItemId: str = Field(min_length=1)
    name: str = Field(min_length=1)
    variantName: str | None = None
    quantity: int = Field(ge=1)
    unitPrice: float = Field(ge=0)
    notes: str | None = None


class CreateOrderIn(BaseModel):
    orderType: Literal["DINE_IN", "TAKEAWAY", "DELIVERY", "WALK_IN"] = "DINE_IN"
    tableId: str | None = None
    customerId: str | None = None
    discountAmount: float = Field(default=0, ge=0)
    deliveryDate: str | None = None
    deliveryTime: str | None = None
    items: list[OrderItemIn] = Field(min_length=1)

    @field_validator("deliveryDate")
    @classmethod
    def validate_delivery_date(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        try:
            datetime.strptime(cleaned, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("Invalid deliveryDate format. Use YYYY-MM-DD") from exc
        return cleaned

    @field_validator("deliveryTime")
    @classmethod
    def validate_delivery_time(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        try:
            datetime.strptime(cleaned, "%H:%M")
        except ValueError as exc:
            raise ValueError("Invalid deliveryTime format. Use HH:MM") from exc
        return cleaned


class PaymentIn(BaseModel):
    method: Literal["CASH", "CARD", "UPI"]
    amount: float = Field(ge=0)
    reference: str | None = None


class SettleOrderIn(BaseModel):
    payments: list[PaymentIn] = Field(min_length=1)


class KotStatusIn(BaseModel):
    kotStatus: Literal["PENDING", "PREPARING", "READY", "SERVED"]
