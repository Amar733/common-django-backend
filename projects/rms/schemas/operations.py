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


class CrudPermissionIn(BaseModel):
    create: bool = False
    read: bool = False
    update: bool = False
    delete: bool = False


class RoleIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    key: str | None = None
    description: str = Field(default="", max_length=240)
    permissions: dict[str, CrudPermissionIn]

    @field_validator("key")
    @classmethod
    def validate_key(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = re.sub(r"[^A-Z0-9_]+", "_", v.strip().upper()).strip("_")
        if not cleaned:
            return None
        if len(cleaned) < 2 or len(cleaned) > 40:
            raise ValueError("Role key must be between 2 and 40 characters")
        return cleaned


class RolePatchIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=60)
    description: str | None = Field(default=None, max_length=240)
    permissions: dict[str, CrudPermissionIn] | None = None


class StaffIn(BaseModel):
    name: str = Field(min_length=2)
    email: str
    password: str = Field(min_length=6)
    role: str = Field(min_length=2, max_length=40)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email")
        return cleaned

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str) -> str:
        return v.strip().upper()


class StaffStatusIn(BaseModel):
    isActive: bool | None = None
    role: str | None = Field(default=None, min_length=2, max_length=40)

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return v.strip().upper()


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
