from datetime import timedelta
from typing import Literal
import jwt
from django.conf import settings
from django.http import HttpRequest, HttpResponse
from ninja.errors import HttpError
from ninja.security.base import AuthBase
from pydantic import BaseModel

from projects.rms.core.db import get_db
from projects.rms.core.utils import now_utc, parse_object_id

UserRole = str


class AuthUser(BaseModel):
    userId: str
    businessId: str | None = None
    outletId: str | None = None
    role: UserRole
    email: str
    name: str


def _get_jwt_secret() -> str:
    secret = settings.JWT_SECRET
    if not secret:
        raise RuntimeError("JWT_SECRET is not configured")
    return secret


def sign_jwt(payload: AuthUser) -> str:
    """Sign an HS256 JWT valid for 7 days, matching Express backend claims."""
    now = now_utc()
    claims: dict = {
        "userId": payload.userId,
        "role": payload.role,
        "email": payload.email,
        "name": payload.name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=7)).timestamp()),
    }
    if payload.businessId:
        claims["businessId"] = payload.businessId
    if payload.outletId:
        claims["outletId"] = payload.outletId
    return jwt.encode(claims, _get_jwt_secret(), algorithm="HS256")


def decode_jwt(token: str) -> AuthUser:
    """Verify and decode an HS256 JWT token."""
    try:
        decoded = jwt.decode(token, _get_jwt_secret(), algorithms=["HS256"])
        return AuthUser(
            userId=str(decoded["userId"]),
            businessId=decoded.get("businessId"),
            outletId=decoded.get("outletId"),
            role=decoded["role"],
            email=decoded["email"],
            name=decoded["name"],
        )
    except Exception as exc:
        raise HttpError(401, "Invalid or expired session") from exc


def extract_token(request: HttpRequest) -> str | None:
    """Read JWT from explicit Authorization: Bearer header or foodu_session HTTP-only cookie."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.COOKIES.get(settings.SESSION_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


def _session_cookie_flags() -> tuple[bool, str]:
    samesite = getattr(
        settings,
        "RMS_SESSION_COOKIE_SAMESITE",
        "Lax" if settings.DEBUG else "None",
    )
    secure = getattr(
        settings,
        "RMS_SESSION_COOKIE_SECURE",
        (not settings.DEBUG) or (samesite.lower() == "none"),
    )
    return bool(secure), samesite


def set_session_cookie(response: HttpResponse, token: str) -> None:
    """Set foodu_session HTTP-only cookie matching Express backend options."""
    secure, samesite = _session_cookie_flags()
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=token,
        max_age=7 * 24 * 60 * 60,
        path="/",
        secure=secure,
        httponly=True,
        samesite=samesite,
    )


def clear_session_cookie(response: HttpResponse) -> None:
    """Clear foodu_session cookie on logout."""
    secure, samesite = _session_cookie_flags()
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value="",
        max_age=0,
        expires="Thu, 01 Jan 1970 00:00:00 GMT",
        path="/",
        secure=secure,
        httponly=True,
        samesite=samesite,
    )


class JWTAuth(AuthBase):
    """Django Ninja auth supporting foodu_session cookie or Bearer token."""

    openapi_type = "http"
    openapi_scheme = "bearer"

    def __call__(self, request: HttpRequest) -> AuthUser | None:
        token = extract_token(request)
        if not token:
            return None
        return decode_jwt(token)


class TenantAuth(JWTAuth):
    """JWTAuth + tenant isolation check verifying Business exists and is ACTIVE."""

    def __call__(self, request: HttpRequest) -> AuthUser | None:
        user = super().__call__(request)
        if user is None:
            return None
        if not user.businessId:
            raise HttpError(403, "Tenant business context required")

        db = get_db()
        business = db.businesses.find_one(
            {"_id": parse_object_id(user.businessId, "businessId")},
            {"status": 1},
        )
        if not business:
            raise HttpError(403, "Business not found")
        if business.get("status") != "ACTIVE":
            raise HttpError(403, "Business account is suspended")
        return user


def require_roles(request: HttpRequest, *allowed_roles: str) -> AuthUser:
    """Ensure authenticated user holds one of the allowed roles."""
    user: AuthUser | None = getattr(request, "auth", None)
    if not user:
        raise HttpError(401, "Authentication required")
    if user.role not in allowed_roles:
        raise HttpError(403, "Insufficient permissions")
    return user
