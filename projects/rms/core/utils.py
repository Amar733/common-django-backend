import re
from datetime import datetime, timezone
import bcrypt
from bson import ObjectId
from ninja.errors import HttpError


def now_utc() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(timezone.utc)


def parse_object_id(value: str, field_name: str = "id") -> ObjectId:
    """Parse a hex string into ObjectId or raise HTTP 400."""
    if not isinstance(value, str) or not ObjectId.is_valid(value):
        raise HttpError(400, f"Invalid {field_name}")
    return ObjectId(value)


def slugify_business_name(name: str) -> str:
    """Convert business name to a URL-safe lowercase slug matching Express backend."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower().strip()).strip("-")
    return slug or "restaurant"


def hash_password(password: str) -> str:
    """Hash password with bcrypt (cost 10) compatible with bcryptjs."""
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=10))
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify plaintext password against stored bcrypt hash."""
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False
