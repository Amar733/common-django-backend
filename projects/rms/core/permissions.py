from typing import Literal

from django.http import HttpRequest
from ninja.errors import HttpError

from projects.rms.core.db import get_db
from projects.rms.core.utils import parse_object_id

PermissionAction = Literal["create", "read", "update", "delete"]
PermissionSection = Literal[
    "dashboard",
    "pos",
    "orders",
    "kds",
    "tables",
    "menu",
    "inventory",
    "customers",
    "salesHistory",
    "reports",
    "staff",
    "settings",
]

PERMISSION_ACTIONS: tuple[PermissionAction, ...] = ("create", "read", "update", "delete")

PERMISSION_SECTIONS: tuple[PermissionSection, ...] = (
    "dashboard",
    "pos",
    "orders",
    "kds",
    "tables",
    "menu",
    "inventory",
    "customers",
    "salesHistory",
    "reports",
    "staff",
    "settings",
)

SYSTEM_ROLE_KEYS: tuple[str, ...] = ("OWNER", "MANAGER", "CASHIER", "CHEF", "WAITER")


def _crud(
    create: bool = False,
    read: bool = False,
    update: bool = False,
    delete: bool = False,
) -> dict[str, bool]:
    return {
        "create": bool(create),
        "read": bool(read),
        "update": bool(update),
        "delete": bool(delete),
    }


def empty_permissions() -> dict[str, dict[str, bool]]:
    return {section: _crud() for section in PERMISSION_SECTIONS}


def full_permissions() -> dict[str, dict[str, bool]]:
    return {section: _crud(True, True, True, True) for section in PERMISSION_SECTIONS}


def normalize_permissions(raw: dict | None) -> dict[str, dict[str, bool]]:
    normalized = empty_permissions()
    if not isinstance(raw, dict):
        return normalized
    for section in PERMISSION_SECTIONS:
        sec_raw = raw.get(section)
        if not isinstance(sec_raw, dict):
            continue
        create = bool(sec_raw.get("create", False))
        read = bool(sec_raw.get("read", False))
        update = bool(sec_raw.get("update", False))
        delete = bool(sec_raw.get("delete", False))
        if create or update or delete:
            read = True
        normalized[section] = _crud(create, read, update, delete)
    return normalized


SYSTEM_ROLE_DEFAULTS: dict[str, dict] = {
    "OWNER": {
        "key": "OWNER",
        "name": "Owner",
        "description": "Full unrestricted access to every section and action.",
        "permissions": full_permissions(),
    },
    "MANAGER": {
        "key": "MANAGER",
        "name": "Manager",
        "description": "Manages daily operations, bills, catalog, staff, reports, and settings.",
        "permissions": full_permissions(),
    },
    "CASHIER": {
        "key": "CASHIER",
        "name": "Cashier",
        "description": "Handles POS billing, orders, customer lookup, and sales history.",
        "permissions": {
            "dashboard": _crud(read=True),
            "pos": _crud(create=True, read=True),
            "orders": _crud(create=True, read=True),
            "kds": _crud(read=True),
            "tables": _crud(read=True),
            "menu": _crud(read=True),
            "inventory": _crud(),
            "customers": _crud(create=True, read=True),
            "salesHistory": _crud(read=True),
            "reports": _crud(),
            "staff": _crud(),
            "settings": _crud(),
        },
    },
    "CHEF": {
        "key": "CHEF",
        "name": "Chef",
        "description": "Manages kitchen display tickets and checks menu/inventory.",
        "permissions": {
            "dashboard": _crud(read=True),
            "pos": _crud(),
            "orders": _crud(read=True),
            "kds": _crud(read=True, update=True),
            "tables": _crud(),
            "menu": _crud(read=True),
            "inventory": _crud(read=True, update=True),
            "customers": _crud(),
            "salesHistory": _crud(),
            "reports": _crud(),
            "staff": _crud(),
            "settings": _crud(),
        },
    },
    "WAITER": {
        "key": "WAITER",
        "name": "Waiter",
        "description": "Takes table orders, updates table status, and views menu.",
        "permissions": {
            "dashboard": _crud(read=True),
            "pos": _crud(create=True, read=True),
            "orders": _crud(create=True, read=True),
            "kds": _crud(),
            "tables": _crud(read=True, update=True),
            "menu": _crud(read=True),
            "inventory": _crud(),
            "customers": _crud(read=True),
            "salesHistory": _crud(),
            "reports": _crud(),
            "staff": _crud(),
            "settings": _crud(),
        },
    },
}


def get_effective_permissions(
    db, business_id: str | None, role_key: str
) -> dict[str, dict[str, bool]]:
    key = (role_key or "").strip().upper()
    if key in ("OWNER", "SUPER_ADMIN"):
        return full_permissions()

    if business_id:
        biz_oid = parse_object_id(business_id, "businessId")
        role_doc = db.roles.find_one({"businessId": biz_oid, "key": key})
        if role_doc:
            return normalize_permissions(role_doc.get("permissions"))

    default = SYSTEM_ROLE_DEFAULTS.get(key)
    if default:
        return normalize_permissions(default["permissions"])

    return empty_permissions()


def get_role_display_name(db, business_id: str | None, role_key: str) -> str:
    key = (role_key or "").strip().upper()
    if key == "SUPER_ADMIN":
        return "Super Admin"
    if business_id:
        biz_oid = parse_object_id(business_id, "businessId")
        role_doc = db.roles.find_one({"businessId": biz_oid, "key": key}, {"name": 1})
        if role_doc and role_doc.get("name"):
            return str(role_doc["name"])
    default = SYSTEM_ROLE_DEFAULTS.get(key)
    return str(default["name"]) if default else role_key


def list_business_roles(db, biz_oid) -> list[dict]:
    custom_docs = list(db.roles.find({"businessId": biz_oid}))
    custom_by_key = {str(doc["key"]).upper(): doc for doc in custom_docs}

    user_counts_cursor = db.users.aggregate(
        [
            {"$match": {"businessId": biz_oid, "role": {"$ne": "SUPER_ADMIN"}}},
            {"$group": {"_id": "$role", "count": {"$sum": 1}}},
        ]
    )
    user_counts = {str(row["_id"]).upper(): int(row["count"]) for row in user_counts_cursor}

    roles: list[dict] = []
    for sys_key in SYSTEM_ROLE_KEYS:
        base = SYSTEM_ROLE_DEFAULTS[sys_key]
        override = custom_by_key.pop(sys_key, None) if sys_key != "OWNER" else None
        roles.append(
            {
                "id": str(override["_id"]) if override else sys_key,
                "key": sys_key,
                "name": str(override["name"]) if override and override.get("name") else base["name"],
                "description": (
                    str(override.get("description") or "")
                    if override
                    else base["description"]
                ),
                "isSystem": True,
                "isProtected": sys_key == "OWNER",
                "isCustomized": override is not None,
                "userCount": user_counts.get(sys_key, 0),
                "permissions": (
                    normalize_permissions(override.get("permissions"))
                    if override
                    else normalize_permissions(base["permissions"])
                ),
            }
        )

    for key in sorted(custom_by_key.keys()):
        doc = custom_by_key[key]
        roles.append(
            {
                "id": str(doc["_id"]),
                "key": key,
                "name": str(doc.get("name") or key),
                "description": str(doc.get("description") or ""),
                "isSystem": False,
                "isProtected": False,
                "isCustomized": False,
                "userCount": user_counts.get(key, 0),
                "permissions": normalize_permissions(doc.get("permissions")),
            }
        )

    return roles


def role_exists_for_business(db, biz_oid, role_key: str) -> bool:
    key = (role_key or "").strip().upper()
    if not key or key in ("OWNER", "SUPER_ADMIN"):
        return False
    if key in SYSTEM_ROLE_DEFAULTS:
        return True
    return (
        db.roles.find_one({"businessId": biz_oid, "key": key}, {"_id": 1}) is not None
    )


def _get_cached_permissions(request: HttpRequest) -> dict[str, dict[str, bool]]:
    cached = getattr(request, "_rms_permissions", None)
    if cached is not None:
        return cached
    user = getattr(request, "auth", None)
    if not user:
        raise HttpError(401, "Authentication required")
    perms = get_effective_permissions(get_db(), user.businessId, user.role)
    request._rms_permissions = perms
    return perms


def require_permission(
    request: HttpRequest, section: PermissionSection, action: PermissionAction
) -> None:
    user = getattr(request, "auth", None)
    if not user:
        raise HttpError(401, "Authentication required")
    if user.role in ("OWNER", "SUPER_ADMIN"):
        return
    perms = _get_cached_permissions(request)
    if not perms.get(section, {}).get(action, False):
        raise HttpError(403, f"Insufficient permissions ({section}.{action})")


def require_any_permission(
    request: HttpRequest, checks: list[tuple[PermissionSection, PermissionAction]]
) -> None:
    user = getattr(request, "auth", None)
    if not user:
        raise HttpError(401, "Authentication required")
    if user.role in ("OWNER", "SUPER_ADMIN"):
        return
    perms = _get_cached_permissions(request)
    if not any(perms.get(sec, {}).get(act, False) for sec, act in checks):
        raise HttpError(403, "Insufficient permissions")
