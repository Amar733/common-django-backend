import re
from typing import Literal
from pydantic import BaseModel, Field, field_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterIn(BaseModel):
    businessName: str = Field(min_length=2)
    outletName: str = Field(min_length=2)
    businessType: Literal["DINE_IN", "CAFE", "QSR", "CLOUD_KITCHEN", "CLOTHING"] = "DINE_IN"
    ownerName: str = Field(min_length=2)
    email: str
    phone: str | None = None
    password: str = Field(min_length=6)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Valid email is required")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if cleaned and len(cleaned) < 6:
            raise ValueError("Phone number is required")
        return cleaned or None


class LoginIn(BaseModel):
    email: str
    password: str = Field(min_length=1)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Valid email is required")
        return cleaned
