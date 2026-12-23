from bson import ObjectId
from datetime import datetime, timedelta, timezone
from ninja import Router, Status
from ninja.errors import HttpError
from pymongo import ASCENDING, DESCENDING, ReturnDocument

from projects.rms.apps.tenant_api.schemas import (
    AreaIn,
    CategoryIn,
    CategoryPatchIn,
    MenuItemIn,
    MenuItemPatchIn,
    SettingsPatchIn,
    StockToggleIn,
    TableIn,
    TablePatchIn,
)
from projects.rms.core.auth import TenantAuth, require_roles
from projects.rms.core.db import get_db
from projects.rms.core.utils import now_utc, parse_object_id

router = Router(auth=TenantAuth(), tags=["Tenant"])


def _biz_oid(request) -> ObjectId:
    return parse_object_id(request.auth.businessId, "businessId")


def _resolve_outlet_oid(db, request, biz_oid: ObjectId) -> ObjectId | None:
    if request.auth.outletId:
        return parse_object_id(request.auth.outletId, "outletId")
    outlet = db.outlets.find_one({"businessId": biz_oid}, {"_id": 1})
    return outlet["_id"] if outlet else None


def _serialize_category(c: dict) -> dict:
    return {
        "id": str(c["_id"]),
        "name": c["name"],
        "sortOrder": c.get("sortOrder", 0),
        "isActive": c.get("isActive", True),
    }


def _serialize_menu_item(m: dict) -> dict:
    return {
        "id": str(m["_id"]),
        "categoryId": str(m["categoryId"]),
        "name": m["name"],
        "description": m.get("description"),
        "price": m["price"],
        "taxRate": m.get("taxRate", 5),
        "isVeg": m.get("isVeg", True),
        "inStock": m.get("inStock", True),
        "variants": m.get("variants", []),
    }


def _serialize_table(t: dict) -> dict:
    return {
        "id": str(t["_id"]),
        "areaId": str(t["areaId"]),
        "outletId": str(t["outletId"]),
        "tableNumber": t["tableNumber"],
        "capacity": t.get("capacity", 4),
        "status": t.get("status", "AVAILABLE"),
        "activeOrderId": str(t["activeOrderId"]) if t.get("activeOrderId") else None,
    }


@router.get("/overview")
def get_overview(request):
    db = get_db()
    biz_oid = _biz_oid(request)
    return {
        "categoryCount": db.categories.count_documents({"businessId": biz_oid}),
        "menuCount": db.menuitems.count_documents({"businessId": biz_oid}),
        "tableCount": db.diningtables.count_documents({"businessId": biz_oid}),
    }


# ---------------- CATEGORIES ----------------
@router.get("/categories")
def list_categories(request):
    db = get_db()
    biz_oid = _biz_oid(request)
    cats = list(
        db.categories.find({"businessId": biz_oid}).sort(
            [("sortOrder", ASCENDING), ("createdAt", ASCENDING)]
        )
    )
    return {"categories": [_serialize_category(c) for c in cats]}


@router.post("/categories", response={201: dict})
def create_category(request, payload: CategoryIn):
    db = get_db()
    biz_oid = _biz_oid(request)
    now = now_utc()
    doc = {
        "_id": ObjectId(),
        "businessId": biz_oid,
        "name": payload.name.strip(),
        "sortOrder": payload.sortOrder,
        "isActive": payload.isActive,
        "createdAt": now,
        "updatedAt": now,
    }
    db.categories.insert_one(doc)
    return Status(201, {"category": _serialize_category(doc)})


@router.patch("/categories/{category_id}")
def update_category(request, category_id: str, payload: CategoryPatchIn):
    db = get_db()
    biz_oid = _biz_oid(request)
    cat_oid = parse_object_id(category_id, "categoryId")
    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] is not None:
        updates["name"] = updates["name"].strip()
    updates["updatedAt"] = now_utc()

    cat = db.categories.find_one_and_update(
        {"_id": cat_oid, "businessId": biz_oid},
        {"$set": updates},
        return_document=ReturnDocument.AFTER,
    )
    if not cat:
        raise HttpError(404, "Category not found")
    return {"category": _serialize_category(cat)}


@router.delete("/categories/{category_id}")
def delete_category(request, category_id: str):
    db = get_db()
    biz_oid = _biz_oid(request)
    cat_oid = parse_object_id(category_id, "categoryId")
    result = db.categories.delete_one({"_id": cat_oid, "businessId": biz_oid})
    if result.deleted_count == 0:
        raise HttpError(404, "Category not found")
    return {"ok": True}


# ---------------- MENU ITEMS ----------------
@router.get("/menu-items")
def list_menu_items(request, categoryId: str | None = None):
    db = get_db()
    biz_oid = _biz_oid(request)
    query: dict = {"businessId": biz_oid}
    if categoryId:
        query["categoryId"] = parse_object_id(categoryId, "categoryId")
    items = list(db.menuitems.find(query).sort("createdAt", DESCENDING))
    return {"items": [_serialize_menu_item(m) for m in items]}


@router.post("/menu-items", response={201: dict})
def create_menu_item(request, payload: MenuItemIn):
    db = get_db()
    biz_oid = _biz_oid(request)
    cat_oid = parse_object_id(payload.categoryId, "categoryId")
    now = now_utc()

    doc = {
        "_id": ObjectId(),
        "businessId": biz_oid,
        "categoryId": cat_oid,
        "name": payload.name.strip(),
        "description": payload.description.strip() if payload.description else None,
        "price": payload.price,
        "taxRate": payload.taxRate,
        "isVeg": payload.isVeg,
        "inStock": payload.inStock,
        "variants": [
            {"name": v.name.strip(), "priceDelta": v.priceDelta} for v in payload.variants
        ],
        "createdAt": now,
        "updatedAt": now,
    }
    db.menuitems.insert_one(doc)
    return Status(201, {"item": _serialize_menu_item(doc)})


@router.patch("/menu-items/{item_id}")
def update_menu_item(request, item_id: str, payload: MenuItemPatchIn):
    db = get_db()
    biz_oid = _biz_oid(request)
    item_oid = parse_object_id(item_id, "itemId")
    updates = payload.model_dump(exclude_unset=True)
    if "categoryId" in updates and updates["categoryId"] is not None:
        updates["categoryId"] = parse_object_id(updates["categoryId"], "categoryId")
    if "name" in updates and updates["name"] is not None:
        updates["name"] = updates["name"].strip()
    if "description" in updates and updates["description"] is not None:
        updates["description"] = updates["description"].strip()
    if "variants" in updates and updates["variants"] is not None:
        updates["variants"] = [
            {"name": v["name"].strip(), "priceDelta": v["priceDelta"]}
            for v in updates["variants"]
        ]
    updates["updatedAt"] = now_utc()

    item = db.menuitems.find_one_and_update(
        {"_id": item_oid, "businessId": biz_oid},
        {"$set": updates},
        return_document=ReturnDocument.AFTER,
    )
    if not item:
        raise HttpError(404, "Menu item not found")
    return {"item": _serialize_menu_item(item)}


@router.patch("/menu-items/{item_id}/stock")
def toggle_menu_item_stock(request, item_id: str, payload: StockToggleIn):
    db = get_db()
    biz_oid = _biz_oid(request)
    item_oid = parse_object_id(item_id, "itemId")

    item = db.menuitems.find_one_and_update(
        {"_id": item_oid, "businessId": biz_oid},
        {"$set": {"inStock": payload.inStock, "updatedAt": now_utc()}},
        return_document=ReturnDocument.AFTER,
    )
    if not item:
        raise HttpError(404, "Menu item not found")
    return {"id": str(item["_id"]), "inStock": item["inStock"]}


@router.delete("/menu-items/{item_id}")
def delete_menu_item(request, item_id: str):
    db = get_db()
    biz_oid = _biz_oid(request)
    item_oid = parse_object_id(item_id, "itemId")
    result = db.menuitems.delete_one({"_id": item_oid, "businessId": biz_oid})
    if result.deleted_count == 0:
        raise HttpError(404, "Menu item not found")
    return {"ok": True}


# ---------------- FLOOR AREAS & TABLES ----------------
@router.get("/areas")
def list_areas(request):
    db = get_db()
    biz_oid = _biz_oid(request)
    areas = list(db.floorareas.find({"businessId": biz_oid}).sort("createdAt", ASCENDING))
    return {
        "areas": [
            {
                "id": str(a["_id"]),
                "name": a["name"],
                "outletId": str(a["outletId"]),
            }
            for a in areas
        ]
    }


@router.post("/areas", response={201: dict})
def create_area(request, payload: AreaIn):
    db = get_db()
    biz_oid = _biz_oid(request)
    name = payload.name.strip()
    if not name:
        raise HttpError(400, "Area name is required")

    outlet_oid = _resolve_outlet_oid(db, request, biz_oid)
    if not outlet_oid:
        raise HttpError(400, "No outlet found for business")

    now = now_utc()
    doc = {
        "_id": ObjectId(),
        "businessId": biz_oid,
        "outletId": outlet_oid,
        "name": name,
        "createdAt": now,
        "updatedAt": now,
    }
    db.floorareas.insert_one(doc)
    return Status(
        201,
        {
            "area": {
                "id": str(doc["_id"]),
                "name": doc["name"],
                "outletId": str(doc["outletId"]),
            }
        },
    )


@router.delete("/areas/{area_id}")
def delete_area(request, area_id: str):
    db = get_db()
    biz_oid = _biz_oid(request)
    area_oid = parse_object_id(area_id, "areaId")
    deleted = db.floorareas.find_one_and_delete({"_id": area_oid, "businessId": biz_oid})
    if not deleted:
        raise HttpError(404, "Floor area not found")
    db.diningtables.delete_many({"areaId": deleted["_id"], "businessId": biz_oid})
    return {"ok": True}


@router.get("/tables")
def list_tables(request, areaId: str | None = None):
    db = get_db()
    biz_oid = _biz_oid(request)
    query: dict = {"businessId": biz_oid}
    if areaId:
        query["areaId"] = parse_object_id(areaId, "areaId")
    tables = list(db.diningtables.find(query).sort("tableNumber", ASCENDING))
    return {"tables": [_serialize_table(t) for t in tables]}


@router.post("/tables", response={201: dict})
def create_table(request, payload: TableIn):
    db = get_db()
    biz_oid = _biz_oid(request)
    area_oid = parse_object_id(payload.areaId, "areaId")
    outlet_oid = _resolve_outlet_oid(db, request, biz_oid)
    if not outlet_oid:
        raise HttpError(400, "No outlet found for business")

    now = now_utc()
    doc = {
        "_id": ObjectId(),
        "businessId": biz_oid,
        "outletId": outlet_oid,
        "areaId": area_oid,
        "tableNumber": payload.tableNumber.strip(),
        "capacity": payload.capacity,
        "status": payload.status,
        "activeOrderId": None,
        "createdAt": now,
        "updatedAt": now,
    }
    db.diningtables.insert_one(doc)
    return Status(201, {"table": _serialize_table(doc)})


@router.patch("/tables/{table_id}")
def update_table(request, table_id: str, payload: TablePatchIn):
    db = get_db()
    biz_oid = _biz_oid(request)
    table_oid = parse_object_id(table_id, "tableId")
    updates = payload.model_dump(exclude_unset=True)
    if "areaId" in updates and updates["areaId"] is not None:
        updates["areaId"] = parse_object_id(updates["areaId"], "areaId")
    if "tableNumber" in updates and updates["tableNumber"] is not None:
        updates["tableNumber"] = updates["tableNumber"].strip()
    if updates.get("status") == "AVAILABLE":
        updates["activeOrderId"] = None
    updates["updatedAt"] = now_utc()

    table = db.diningtables.find_one_and_update(
        {"_id": table_oid, "businessId": biz_oid},
        {"$set": updates},
        return_document=ReturnDocument.AFTER,
    )
    if not table:
        raise HttpError(404, "Table not found")
    return {
        "table": {
            "id": str(table["_id"]),
            "areaId": str(table["areaId"]),
            "tableNumber": table["tableNumber"],
            "capacity": table.get("capacity", 4),
            "status": table.get("status", "AVAILABLE"),
            "activeOrderId": (
                str(table["activeOrderId"]) if table.get("activeOrderId") else None
            ),
        }
    }


@router.delete("/tables/{table_id}")
def delete_table(request, table_id: str):
    db = get_db()
    biz_oid = _biz_oid(request)
    table_oid = parse_object_id(table_id, "tableId")
    result = db.diningtables.delete_one({"_id": table_oid, "businessId": biz_oid})
    if result.deleted_count == 0:
        raise HttpError(404, "Table not found")
    return {"ok": True}


# ---------------- RESERVATIONS ----------------
def _serialize_reservation(r: dict) -> dict:
    table_id = r.get("tableId") or r.get("diningTableId")
    customer_id = r.get("customerId")
    return {
        "id": str(r["_id"]),
        "date": r.get("date") or r.get("reservationDate"),
        "reservationTime": r.get("reservationTime") or r.get("time"),
        "customerName": r.get("customerName") or r.get("name"),
        "customerPhone": r.get("customerPhone") or r.get("phone"),
        "partySize": r.get("partySize") or r.get("guests") or r.get("guestCount", 0),
        "tableId": str(table_id) if table_id else None,
        "customerId": str(customer_id) if customer_id else None,
        "status": r.get("status", "PENDING"),
        "notes": r.get("notes"),
        "createdAt": r.get("createdAt"),
        "updatedAt": r.get("updatedAt"),
    }


@router.get("/reservations")
def list_reservations(request, date: str | None = None):
    db = get_db()
    biz_oid = _biz_oid(request)
    query: dict = {"businessId": biz_oid}

    outlet_oid = _resolve_outlet_oid(db, request, biz_oid)
    if outlet_oid:
        query["outletId"] = outlet_oid

    if date:
        try:
            selected = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise HttpError(400, "Invalid date format. Use YYYY-MM-DD") from exc

        next_day = selected + timedelta(days=1)
        query["$or"] = [
            {"date": date},
            {"reservationDate": date},
            {"date": {"$gte": selected, "$lt": next_day}},
            {"reservationDate": {"$gte": selected, "$lt": next_day}},
        ]

    reservations = list(
        db.reservations.find(query).sort(
            [("reservationTime", ASCENDING), ("createdAt", DESCENDING)]
        )
    )
    return {"reservations": [_serialize_reservation(r) for r in reservations]}


# ---------------- SETTINGS ----------------
@router.get("/settings")
def get_settings(request):
    db = get_db()
    biz_oid = _biz_oid(request)
    business = db.businesses.find_one({"_id": biz_oid})
    if not business:
        raise HttpError(404, "Business not found")

    outlet_oid = _resolve_outlet_oid(db, request, biz_oid)
    outlet = db.outlets.find_one({"_id": outlet_oid}) if outlet_oid else None

    return {
        "business": {
            "id": str(business["_id"]),
            "name": business["name"],
            "phone": business.get("phone") or "",
            "gstNumber": business.get("gstNumber") or "",
            "currency": business.get("currency", "INR"),
        },
        "outlet": (
            {
                "id": str(outlet["_id"]),
                "name": outlet["name"],
                "address": outlet.get("address") or "",
                "taxRate": outlet.get("taxRate", 5),
                "invoicePrefix": outlet.get("invoicePrefix", "INV"),
            }
            if outlet
            else None
        ),
    }


@router.patch("/settings")
def update_settings(request, payload: SettingsPatchIn):
    require_roles(request, "OWNER", "MANAGER")
    db = get_db()
    biz_oid = _biz_oid(request)
    now = now_utc()

    biz_updates: dict = {}
    if payload.businessName is not None:
        biz_updates["name"] = payload.businessName.strip()
    if payload.phone is not None:
        biz_updates["phone"] = payload.phone.strip()
    if payload.gstNumber is not None:
        biz_updates["gstNumber"] = payload.gstNumber.strip()
    if payload.currency is not None:
        biz_updates["currency"] = payload.currency.strip()

    outlet_updates: dict = {}
    if payload.outletName is not None:
        outlet_updates["name"] = payload.outletName.strip()
    if payload.address is not None:
        outlet_updates["address"] = payload.address.strip()
    if payload.taxRate is not None:
        outlet_updates["taxRate"] = payload.taxRate
    if payload.invoicePrefix is not None:
        outlet_updates["invoicePrefix"] = payload.invoicePrefix.strip()

    if biz_updates:
        biz_updates["updatedAt"] = now
        business = db.businesses.find_one_and_update(
            {"_id": biz_oid},
            {"$set": biz_updates},
            return_document=ReturnDocument.AFTER,
        )
    else:
        business = db.businesses.find_one({"_id": biz_oid})

    outlet_filter = (
        {"_id": parse_object_id(request.auth.outletId, "outletId")}
        if request.auth.outletId
        else {"businessId": biz_oid}
    )
    if outlet_updates:
        outlet_updates["updatedAt"] = now
        outlet = db.outlets.find_one_and_update(
            outlet_filter,
            {"$set": outlet_updates},
            return_document=ReturnDocument.AFTER,
        )
    else:
        outlet = db.outlets.find_one(outlet_filter)

    return {
        "business": (
            {
                "id": str(business["_id"]),
                "name": business["name"],
                "phone": business.get("phone") or "",
                "gstNumber": business.get("gstNumber") or "",
                "currency": business.get("currency", "INR"),
            }
            if business
            else None
        ),
        "outlet": (
            {
                "id": str(outlet["_id"]),
                "name": outlet["name"],
                "address": outlet.get("address") or "",
                "taxRate": outlet.get("taxRate", 5),
                "invoicePrefix": outlet.get("invoicePrefix", "INV"),
            }
            if outlet
            else None
        ),
    }
