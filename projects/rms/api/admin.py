import re
from ninja import Router
from ninja.errors import HttpError
from pymongo import DESCENDING, ReturnDocument

from projects.rms.schemas.admin import PlanPatchIn, StatusPatchIn
from projects.rms.core.auth import JWTAuth, require_roles
from projects.rms.core.db import get_db
from projects.rms.core.modules import VALID_BUSINESS_TYPES, resolve_business_modules
from projects.rms.core.utils import now_utc, parse_object_id

router = Router(auth=JWTAuth(), tags=["Super Admin"])


@router.get("/stats")
def get_stats(request):
    require_roles(request, "SUPER_ADMIN")
    db = get_db()

    total_businesses = db.businesses.count_documents({})
    active_businesses = db.businesses.count_documents({"status": "ACTIVE"})
    suspended_businesses = db.businesses.count_documents({"status": "SUSPENDED"})
    total_outlets = db.outlets.count_documents({})
    total_users = db.users.count_documents({"role": {"$ne": "SUPER_ADMIN"}})
    recent_signups = list(
        db.businesses.find().sort("createdAt", DESCENDING).limit(5)
    )

    return {
        "totalBusinesses": total_businesses,
        "activeBusinesses": active_businesses,
        "suspendedBusinesses": suspended_businesses,
        "totalOutlets": total_outlets,
        "totalUsers": total_users,
        "recentSignups": [
            {
                "id": str(b["_id"]),
                "name": b["name"],
                "slug": b["slug"],
                "businessType": b.get("businessType", "DINE_IN"),
                "plan": b.get("plan", "TRIAL"),
                "status": b.get("status", "ACTIVE"),
                "createdAt": b.get("createdAt"),
            }
            for b in recent_signups
        ],
    }


@router.get("/businesses")
def list_businesses(
    request,
    search: str = "",
    status: str = "",
    plan: str = "",
    businessType: str = "",
    page: int = 1,
    limit: int = 20,
):
    require_roles(request, "SUPER_ADMIN")
    db = get_db()

    page = max(1, page)
    limit = min(100, max(1, limit))

    query_filter: dict = {}
    search = search.strip()
    status = status.strip()
    plan = plan.strip()

    if search:
        escaped = re.escape(search)
        query_filter["$or"] = [
            {"name": {"$regex": escaped, "$options": "i"}},
            {"slug": {"$regex": escaped, "$options": "i"}},
        ]
    if status in ("ACTIVE", "SUSPENDED"):
        query_filter["status"] = status
    if plan in ("TRIAL", "STARTER", "GROWTH", "ENTERPRISE"):
        query_filter["plan"] = plan
    business_type = businessType.strip().upper()
    if business_type in VALID_BUSINESS_TYPES:
        query_filter["businessType"] = business_type

    businesses = list(
        db.businesses.find(query_filter)
        .sort("createdAt", DESCENDING)
        .skip((page - 1) * limit)
        .limit(limit)
    )
    total = db.businesses.count_documents(query_filter)

    business_ids = [b["_id"] for b in businesses]
    outlet_map: dict[str, int] = {}
    user_map: dict[str, int] = {}

    if business_ids:
        outlet_counts = db.outlets.aggregate(
            [
                {"$match": {"businessId": {"$in": business_ids}}},
                {"$group": {"_id": "$businessId", "count": {"$sum": 1}}},
            ]
        )
        outlet_map = {str(o["_id"]): o["count"] for o in outlet_counts}

        user_counts = db.users.aggregate(
            [
                {"$match": {"businessId": {"$in": business_ids}}},
                {"$group": {"_id": "$businessId", "count": {"$sum": 1}}},
            ]
        )
        user_map = {str(u["_id"]): u["count"] for u in user_counts}

    return {
        "businesses": [
            {
                "id": str(b["_id"]),
                "name": b["name"],
                "slug": b["slug"],
                "businessType": b.get("businessType", "DINE_IN"),
                "phone": b.get("phone"),
                "plan": b.get("plan", "TRIAL"),
                "status": b.get("status", "ACTIVE"),
                "outletCount": outlet_map.get(str(b["_id"]), 0),
                "userCount": user_map.get(str(b["_id"]), 0),
                "createdAt": b.get("createdAt"),
            }
            for b in businesses
        ],
        "total": total,
        "page": page,
        "limit": limit,
    }


@router.get("/businesses/{business_id}")
def get_business_detail(request, business_id: str):
    require_roles(request, "SUPER_ADMIN")
    db = get_db()
    biz_oid = parse_object_id(business_id, "businessId")

    business = db.businesses.find_one({"_id": biz_oid})
    if not business:
        raise HttpError(404, "Business not found")

    outlets = list(db.outlets.find({"businessId": biz_oid}))
    users = list(db.users.find({"businessId": biz_oid}, {"passwordHash": 0}))

    return {
        "business": {
            "id": str(business["_id"]),
            "name": business["name"],
            "slug": business["slug"],
            "businessType": business.get("businessType", "DINE_IN"),
            "modules": resolve_business_modules(business),
            "phone": business.get("phone"),
            "gstNumber": business.get("gstNumber"),
            "currency": business.get("currency", "INR"),
            "plan": business.get("plan", "TRIAL"),
            "status": business.get("status", "ACTIVE"),
            "createdAt": business.get("createdAt"),
        },
        "outlets": [
            {
                "id": str(o["_id"]),
                "name": o["name"],
                "address": o.get("address"),
                "phone": o.get("phone"),
                "taxRate": o.get("taxRate", 5),
                "invoicePrefix": o.get("invoicePrefix", "INV"),
                "isActive": o.get("isActive", True),
            }
            for o in outlets
        ],
        "users": [
            {
                "id": str(u["_id"]),
                "name": u["name"],
                "email": u["email"],
                "role": u["role"],
                "isActive": u.get("isActive", True),
                "createdAt": u.get("createdAt"),
            }
            for u in users
        ],
    }


@router.patch("/businesses/{business_id}/status")
def update_business_status(request, business_id: str, payload: StatusPatchIn):
    require_roles(request, "SUPER_ADMIN")
    db = get_db()
    biz_oid = parse_object_id(business_id, "businessId")

    business = db.businesses.find_one_and_update(
        {"_id": biz_oid},
        {"$set": {"status": payload.status, "updatedAt": now_utc()}},
        return_document=ReturnDocument.AFTER,
    )
    if not business:
        raise HttpError(404, "Business not found")

    return {
        "business": {
            "id": str(business["_id"]),
            "name": business["name"],
            "status": business["status"],
        }
    }


@router.patch("/businesses/{business_id}/plan")
def update_business_plan(request, business_id: str, payload: PlanPatchIn):
    require_roles(request, "SUPER_ADMIN")
    db = get_db()
    biz_oid = parse_object_id(business_id, "businessId")

    business = db.businesses.find_one_and_update(
        {"_id": biz_oid},
        {"$set": {"plan": payload.plan, "updatedAt": now_utc()}},
        return_document=ReturnDocument.AFTER,
    )
    if not business:
        raise HttpError(404, "Business not found")

    return {
        "business": {
            "id": str(business["_id"]),
            "name": business["name"],
            "plan": business["plan"],
        }
    }
