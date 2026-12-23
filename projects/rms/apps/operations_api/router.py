import re
from datetime import datetime, timezone
from bson import ObjectId
from ninja import Query, Router, Status
from ninja.errors import HttpError
from pymongo import ASCENDING, DESCENDING, ReturnDocument

from projects.rms.apps.operations_api.schemas import (
    AdjustStockIn,
    CustomerIn,
    CustomerPatchIn,
    IngredientIn,
    StaffIn,
    StaffStatusIn,
)
from projects.rms.core.auth import TenantAuth, require_roles
from projects.rms.core.db import get_db
from projects.rms.core.utils import hash_password, now_utc, parse_object_id

router = Router(auth=TenantAuth(), tags=["Operations"])


def _biz_oid(request) -> ObjectId:
    return parse_object_id(request.auth.businessId, "businessId")


def _serialize_ingredient(i: dict) -> dict:
    current_stock = float(i.get("currentStock", 0))
    min_threshold = float(i.get("minThreshold", 5))
    return {
        "id": str(i["_id"]),
        "name": i["name"],
        "unit": i.get("unit", "kg"),
        "currentStock": current_stock,
        "minThreshold": min_threshold,
        "costPerUnit": float(i.get("costPerUnit", 0)),
        "isLow": current_stock <= min_threshold,
    }


def _serialize_customer(c: dict) -> dict:
    return {
        "id": str(c["_id"]),
        "name": c["name"],
        "phone": c["phone"],
        "email": c.get("email") or "",
        "loyaltyPoints": c.get("loyaltyPoints", 0),
        "totalVisits": c.get("totalVisits", 0),
        "totalSpent": c.get("totalSpent", 0),
        "notes": c.get("notes") or "",
        "createdAt": c.get("createdAt"),
    }


def _parse_iso_date(value: str) -> datetime:
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise HttpError(400, f"Invalid date format: {value}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


# ---------------- INVENTORY ----------------
@router.get("/inventory")
def list_inventory(request):
    db = get_db()
    biz_oid = _biz_oid(request)
    ingredients = list(db.ingredients.find({"businessId": biz_oid}).sort("name", ASCENDING))
    return {"ingredients": [_serialize_ingredient(i) for i in ingredients]}


@router.post("/inventory", response={201: dict})
def create_ingredient(request, payload: IngredientIn):
    db = get_db()
    biz_oid = _biz_oid(request)
    now = now_utc()
    doc = {
        "_id": ObjectId(),
        "businessId": biz_oid,
        "name": payload.name.strip(),
        "unit": payload.unit.strip(),
        "currentStock": payload.currentStock,
        "minThreshold": payload.minThreshold,
        "costPerUnit": payload.costPerUnit,
        "createdAt": now,
        "updatedAt": now,
    }
    db.ingredients.insert_one(doc)
    return Status(201, {"ingredient": _serialize_ingredient(doc)})


@router.post("/inventory/{ingredient_id}/adjust")
def adjust_inventory(request, ingredient_id: str, payload: AdjustStockIn):
    if payload.type != "ADJUSTMENT" and payload.quantity <= 0:
        raise HttpError(400, "Invalid adjustment payload")

    db = get_db()
    biz_oid = _biz_oid(request)
    ing_oid = parse_object_id(ingredient_id, "ingredientId")

    ing = db.ingredients.find_one({"_id": ing_oid, "businessId": biz_oid})
    if not ing:
        raise HttpError(404, "Ingredient not found")

    delta = -abs(payload.quantity) if payload.type == "WASTAGE" else payload.quantity
    new_stock = max(0.0, float(ing.get("currentStock", 0)) + delta)
    now = now_utc()

    db.ingredients.update_one(
        {"_id": ing_oid, "businessId": biz_oid},
        {"$set": {"currentStock": new_stock, "updatedAt": now}},
    )
    db.stockmovements.insert_one(
        {
            "_id": ObjectId(),
            "businessId": biz_oid,
            "ingredientId": ing_oid,
            "type": payload.type,
            "quantity": delta,
            "notes": payload.notes,
            "createdAt": now,
        }
    )

    return {
        "id": str(ing_oid),
        "currentStock": new_stock,
        "isLow": new_stock <= float(ing.get("minThreshold", 5)),
    }


# ---------------- STAFF ----------------
@router.get("/staff")
def list_staff(request):
    require_roles(request, "OWNER", "MANAGER")
    db = get_db()
    biz_oid = _biz_oid(request)
    staff = list(
        db.users.find(
            {"businessId": biz_oid, "role": {"$ne": "SUPER_ADMIN"}},
            {"passwordHash": 0},
        ).sort("createdAt", DESCENDING)
    )
    return {
        "staff": [
            {
                "id": str(s["_id"]),
                "name": s["name"],
                "email": s["email"],
                "role": s["role"],
                "isActive": s.get("isActive", True),
            }
            for s in staff
        ]
    }


@router.post("/staff", response={201: dict})
def create_staff(request, payload: StaffIn):
    require_roles(request, "OWNER", "MANAGER")
    db = get_db()
    biz_oid = _biz_oid(request)
    email = payload.email.lower().strip()

    if db.users.find_one({"email": email}, {"_id": 1}):
        raise HttpError(409, "Email already exists")

    outlet_oid = (
        parse_object_id(request.auth.outletId, "outletId")
        if request.auth.outletId
        else None
    )
    now = now_utc()
    doc = {
        "_id": ObjectId(),
        "businessId": biz_oid,
        "outletId": outlet_oid,
        "name": payload.name.strip(),
        "email": email,
        "passwordHash": hash_password(payload.password),
        "role": payload.role,
        "isActive": True,
        "createdAt": now,
        "updatedAt": now,
    }
    db.users.insert_one(doc)
    return Status(
        201,
        {
            "staff": {
                "id": str(doc["_id"]),
                "name": doc["name"],
                "email": doc["email"],
                "role": doc["role"],
                "isActive": doc["isActive"],
            }
        },
    )


@router.patch("/staff/{staff_id}")
def update_staff_status(request, staff_id: str, payload: StaffStatusIn):
    require_roles(request, "OWNER", "MANAGER")
    db = get_db()
    biz_oid = _biz_oid(request)
    staff_oid = parse_object_id(staff_id, "staffId")

    user = db.users.find_one_and_update(
        {"_id": staff_oid, "businessId": biz_oid, "role": {"$ne": "OWNER"}},
        {"$set": {"isActive": payload.isActive, "updatedAt": now_utc()}},
        projection={"passwordHash": 0},
        return_document=ReturnDocument.AFTER,
    )
    if not user:
        raise HttpError(404, "Staff member not found")

    return {"id": str(user["_id"]), "isActive": user.get("isActive", True)}


# ---------------- REPORTS ----------------
@router.get("/reports/summary")
def reports_summary(
    request,
    from_date: str | None = Query(default=None, alias="from"),
    to_date: str | None = Query(default=None, alias="to"),
):
    db = get_db()
    biz_oid = _biz_oid(request)
    match_filter: dict = {"businessId": biz_oid, "status": "PAID"}

    created_filter: dict = {}
    if from_date:
        created_filter["$gte"] = _parse_iso_date(from_date)
    if to_date:
        created_filter["$lte"] = _parse_iso_date(to_date)
    if created_filter:
        match_filter["createdAt"] = created_filter

    totals_cursor = list(
        db.orders.aggregate(
            [
                {"$match": match_filter},
                {
                    "$group": {
                        "_id": None,
                        "orderCount": {"$sum": 1},
                        "totalRevenue": {"$sum": "$totalAmount"},
                        "totalGst": {"$sum": "$taxAmount"},
                    }
                },
            ]
        )
    )
    summary_row = totals_cursor[0] if totals_cursor else {}
    order_count = int(summary_row.get("orderCount", 0))
    total_revenue = float(summary_row.get("totalRevenue", 0.0))
    total_gst = float(summary_row.get("totalGst", 0.0))
    avg_order_value = (total_revenue / order_count) if order_count > 0 else 0.0

    payment_breakdown: dict[str, float] = {"CASH": 0, "UPI": 0, "CARD": 0}
    payment_rows = db.orders.aggregate(
        [
            {"$match": match_filter},
            {"$unwind": "$payments"},
            {
                "$group": {
                    "_id": "$payments.method",
                    "amount": {"$sum": "$payments.amount"},
                }
            },
        ]
    )
    for row in payment_rows:
        method = row.get("_id")
        if method:
            payment_breakdown[method] = round(float(row.get("amount", 0.0)), 2)

    top_items_rows = db.orders.aggregate(
        [
            {"$match": match_filter},
            {"$unwind": "$items"},
            {
                "$group": {
                    "_id": "$items.name",
                    "quantity": {"$sum": "$items.quantity"},
                    "revenue": {
                        "$sum": {"$multiply": ["$items.quantity", "$items.unitPrice"]}
                    },
                }
            },
            {"$sort": {"quantity": -1}},
            {"$limit": 10},
        ]
    )
    top_items = [
        {
            "name": row["_id"],
            "quantity": int(row["quantity"]),
            "revenue": round(float(row["revenue"]), 2),
        }
        for row in top_items_rows
    ]

    return {
        "orderCount": order_count,
        "totalRevenue": round(total_revenue, 2),
        "totalGst": round(total_gst, 2),
        "avgOrderValue": round(avg_order_value, 2),
        "paymentBreakdown": payment_breakdown,
        "topItems": top_items,
    }


# ---------------- CUSTOMERS ----------------
@router.get("/customers")
def list_customers(request, search: str = ""):
    db = get_db()
    biz_oid = _biz_oid(request)
    query: dict = {"businessId": biz_oid}
    cleaned = search.strip()
    if cleaned:
        escaped = re.escape(cleaned)
        regex = {"$regex": escaped, "$options": "i"}
        query["$or"] = [{"name": regex}, {"phone": regex}, {"email": regex}]

    customers = list(db.customers.find(query).sort("updatedAt", DESCENDING).limit(200))
    return {"customers": [_serialize_customer(c) for c in customers]}


@router.post("/customers", response={201: dict})
def create_customer(request, payload: CustomerIn):
    db = get_db()
    biz_oid = _biz_oid(request)
    phone = payload.phone.strip()

    if db.customers.find_one({"businessId": biz_oid, "phone": phone}, {"_id": 1}):
        raise HttpError(409, "A customer with this phone number already exists")

    now = now_utc()
    doc: dict = {
        "_id": ObjectId(),
        "businessId": biz_oid,
        "name": payload.name.strip(),
        "phone": phone,
        "loyaltyPoints": payload.loyaltyPoints,
        "totalVisits": payload.totalVisits,
        "totalSpent": payload.totalSpent,
        "createdAt": now,
        "updatedAt": now,
    }
    if payload.email:
        doc["email"] = payload.email
    if payload.notes and payload.notes.strip():
        doc["notes"] = payload.notes.strip()

    db.customers.insert_one(doc)
    return Status(201, {"customer": _serialize_customer(doc)})


@router.patch("/customers/{customer_id}")
def update_customer(request, customer_id: str, payload: CustomerPatchIn):
    db = get_db()
    biz_oid = _biz_oid(request)
    cust_oid = parse_object_id(customer_id, "customerId")

    updates = payload.model_dump(exclude_unset=True)
    if "phone" in updates and updates["phone"] is not None:
        phone = updates["phone"].strip()
        duplicate = db.customers.find_one(
            {"_id": {"$ne": cust_oid}, "businessId": biz_oid, "phone": phone},
            {"_id": 1},
        )
        if duplicate:
            raise HttpError(409, "Another customer already uses this phone number")
        updates["phone"] = phone

    if "name" in updates and updates["name"] is not None:
        updates["name"] = updates["name"].strip()
    if "notes" in updates and updates["notes"] is not None:
        updates["notes"] = updates["notes"].strip()
    updates["updatedAt"] = now_utc()

    customer = db.customers.find_one_and_update(
        {"_id": cust_oid, "businessId": biz_oid},
        {"$set": updates},
        return_document=ReturnDocument.AFTER,
    )
    if not customer:
        raise HttpError(404, "Customer not found")

    return {"customer": _serialize_customer(customer)}


@router.delete("/customers/{customer_id}")
def delete_customer(request, customer_id: str):
    db = get_db()
    biz_oid = _biz_oid(request)
    cust_oid = parse_object_id(customer_id, "customerId")
    result = db.customers.delete_one({"_id": cust_oid, "businessId": biz_oid})
    if result.deleted_count == 0:
        raise HttpError(404, "Customer not found")
    return {"ok": True}
