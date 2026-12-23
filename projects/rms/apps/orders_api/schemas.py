from typing import Literal
from pydantic import BaseModel, Field


class OrderItemIn(BaseModel):
    menuItemId: str = Field(min_length=1)
    name: str = Field(min_length=1)
    variantName: str | None = None
    quantity: int = Field(ge=1)
    unitPrice: float = Field(ge=0)
    notes: str | None = None


class CreateOrderIn(BaseModel):
    orderType: Literal["DINE_IN", "TAKEAWAY", "DELIVERY"] = "DINE_IN"
    tableId: str | None = None
    discountAmount: float = Field(default=0, ge=0)
    items: list[OrderItemIn] = Field(min_length=1)


class PaymentIn(BaseModel):
    method: Literal["CASH", "CARD", "UPI"]
    amount: float = Field(ge=0)
    reference: str | None = None


class SettleOrderIn(BaseModel):
    payments: list[PaymentIn] = Field(min_length=1)


class KotStatusIn(BaseModel):
    kotStatus: Literal["PENDING", "PREPARING", "READY", "SERVED"]
