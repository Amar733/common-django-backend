import math
import re
from typing import Literal
from pydantic import BaseModel, Field, field_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class IngredientIn(BaseModel):
    name: str = Field(min_length=1)
    unit: str = Field(default="kg", min_length=1)
    currentStock: float = Field(default=0, ge=0)
    minThreshold: float = Field(default=5, ge=0)
    costPerUnit: float = Field(default=0, ge=0)


class AdjustStockIn(BaseModel):
    type: Literal["PURCHASE", "WASTAGE", "ADJUSTMENT"]
    quantity: float
    notes: str | None = None

    @field_validator("quantity")
    @classmethod
    def validate_finite(cls, v: float) -> float:
        if not math.isfinite(v):
            raise ValueError("Invalid adjustment payload")
        return v


class StaffIn(BaseModel):
    name: str = Field(min_length=2)
    email: str
    password: str = Field(min_length=6)
    role: Literal["MANAGER", "CASHIER", "CHEF", "WAITER"]

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email")
        return cleaned


class StaffStatusIn(BaseModel):
    isActive: bool


class CustomerIn(BaseModel):
    name: str = Field(min_length=1)
    phone: str = Field(min_length=5)
    email: str | None = None
    loyaltyPoints: int = Field(default=0, ge=0)
    totalVisits: int = Field(default=0, ge=0)
    totalSpent: float = Field(default=0, ge=0)
    notes: str | None = None

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip().lower()
        if not cleaned:
            return ""
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email")
        return cleaned


class CustomerPatchIn(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    phone: str | None = Field(default=None, min_length=5)
    email: str | None = None
    loyaltyPoints: int | None = Field(default=None, ge=0)
    totalVisits: int | None = Field(default=None, ge=0)
    totalSpent: float | None = Field(default=None, ge=0)
    notes: str | None = None

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip().lower()
        if not cleaned:
            return ""
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email")
        return cleaned
