from bson import ObjectId
from datetime import datetime, timedelta, timezone
from ninja import Router, Status
from ninja.errors import HttpError
from pymongo import ASCENDING, DESCENDING, ReturnDocument

from projects.rms.schemas.tenant import (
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
from projects.rms.core.auth import TenantAuth
from projects.rms.core.db import get_db
from projects.rms.core.permissions import require_any_permission, require_permission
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


def _clean_opt_str(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _normalize_variant(v: dict) -> dict:
    doc: dict = {
        "name": str(v["name"]).strip(),
        "priceDelta": float(v.get("priceDelta", 0) or 0),
    }
    size = _clean_opt_str(v.get("size"))
    color = _clean_opt_str(v.get("color"))
    sku = _clean_opt_str(v.get("sku"))
    barcode = _clean_opt_str(v.get("barcode"))
    if size is not None:
        doc["size"] = size
    if color is not None:
        doc["color"] = color
    if sku is not None:
        doc["sku"] = sku
    if barcode is not None:
        doc["barcode"] = barcode
    if v.get("stockQty") is not None:
        doc["stockQty"] = float(v["stockQty"])
    return doc


def _compute_total_stock(m: dict) -> float | None:
    if not m.get("trackInventory"):
        return None
    variants = m.get("variants") or []
    variant_stocks = [
        float(v["stockQty"]) for v in variants if v.get("stockQty") is not None
    ]
    if variants and variant_stocks:
        return sum(variant_stocks)
    if m.get("stockQty") is not None:
        return float(m["stockQty"])
    return None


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
        "brand": m.get("brand"),
        "sku": m.get("sku"),
        "barcode": m.get("barcode"),
        "hsnCode": m.get("hsnCode"),
        "mrp": m.get("mrp"),
        "costPrice": m.get("costPrice"),
        "trackInventory": bool(m.get("trackInventory", False)),
        "stockQty": m.get("stockQty"),
        "totalStock": _compute_total_stock(m),
        "variants": [
            {
                "name": v.get("name", ""),
                "priceDelta": float(v.get("priceDelta", 0) or 0),
                "size": v.get("size"),
                "color": v.get("color"),
                "sku": v.get("sku"),
                "barcode": v.get("barcode"),
                "stockQty": v.get("stockQty"),
            }
            for v in m.get("variants", [])
        ],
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
    require_permission(request, "dashboard", "read")
    db = get_db()
    biz_oid = _biz_oid(request)
    return {
        "categoryCount": db.categories.count_documents({"businessId": biz_oid}),
        "menuCount": db.menuitems.count_documents({"businessId": biz_oid}),
        "tableCount": db.diningtables.count_documents({"businessId": biz_oid}),
    }


@router.get("/sales-history")
def get_sales_history(
    request,
    dateFrom: str | None = None,
    dateTo: str | None = None,
    status: str | None = None,
):
    require_permission(request, "salesHistory", "read")
    db = get_db()
    biz_oid = _biz_oid(request)
    query: dict = {"businessId": biz_oid}

    outlet_oid = _resolve_outlet_oid(db, request, biz_oid)
    if outlet_oid:
        query["outletId"] = outlet_oid

    date_filter: dict = {}
    ist_tz = timezone(timedelta(hours=5, minutes=30))
    if dateFrom:
        try:
            from_date = datetime.strptime(dateFrom, "%Y-%m-%d").replace(tzinfo=ist_tz)
            date_filter["$gte"] = from_date.astimezone(timezone.utc)
        except ValueError:
            pass
    if dateTo:
        try:
            to_date = datetime.strptime(dateTo, "%Y-%m-%d").replace(tzinfo=ist_tz)
            date_filter["$lt"] = (to_date + timedelta(days=1)).astimezone(timezone.utc)
        except ValueError:
            pass
    if date_filter:
        query["createdAt"] = date_filter

    status_filter = (status or "").strip().lower()
    if status_filter and status_filter != "all":
        status_map = {
            "completed": ["PAID"],
            "delivered": ["PAID"],
            "cancelled": ["CANCELLED"],
            "pending": ["OPEN", "KOT_SENT", "BILLED"],
        }
        mapped_statuses = status_map.get(status_filter)
        if mapped_statuses:
            query["status"] = {"$in": mapped_statuses}
        else:
            query["status"] = status.upper()

    if not status_filter or status_filter == "all":
        query["status"] = {"$in": ["PAID", "CANCELLED", "OPEN", "KOT_SENT", "BILLED"]}

    orders = list(db.orders.find(query).sort("createdAt", DESCENDING).limit(500))

    transactions = []
    total_sales = 0.0
    total_tax = 0.0
    total_service_charge = 0.0

    for order in orders:
        total = round(float(order.get("totalAmount", 0) or 0), 2)
        subtotal = round(float(order.get("subtotal", 0) or 0), 2)
        tax = round(float(order.get("taxAmount", 0) or 0), 2)

        total_sales += total
        total_tax += tax

        items_count = sum(int(item.get("quantity", 0) or 0) for item in order.get("items", []))

        payments = order.get("payments", [])
        payment_method = "Cash"
        if payments:
            method = str(payments[0].get("method", "") or "").strip()
            if method:
                payment_method = {
                    "CASH": "Cash",
                    "UPI": "UPI",
                    "CARD": "Card",
                    "WALLET": "Wallet",
                }.get(method.upper(), method.title())

        server_name = "Staff"
        created_by_id = order.get("createdById")
        if created_by_id:
            server = db.users.find_one({"_id": created_by_id}, {"name": 1})
            if server and server.get("name"):
                server_name = server["name"]

        raw_status = str(order.get("status", "")).upper()
        display_status = {
            "PAID": "completed",
            "CANCELLED": "cancelled",
            "BILLED": "pending",
            "KOT_SENT": "pending",
            "OPEN": "pending",
        }.get(raw_status, raw_status.lower())

        created_at = order.get("createdAt")
        if hasattr(created_at, "strftime"):
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            created_at_ist = created_at.astimezone(ist_tz)
            date_value = created_at_ist.strftime("%Y-%m-%d")
            time_value = created_at_ist.strftime("%H:%M")
        else:
            date_value = ""
            time_value = ""

        transactions.append({
            "id": str(order["_id"]),
            "orderNo": order.get("orderNumber", ""),
            "date": date_value,
            "time": time_value,
            "customerName": order.get("customerName") or "Walk-in Customer",
            "items": items_count,
            "subtotal": subtotal,
            "tax": tax,
            "serviceCharge": 0.0,
            "total": total,
            "paymentMethod": payment_method,
            "status": display_status,
            "serverName": server_name,
        })

    total_transactions = len(transactions)
    average_order = total_sales / total_transactions if total_transactions else 0.0

    return {
        "transactions": transactions,
        "summary": {
            "totalSales": round(total_sales, 2),
            "totalTransactions": total_transactions,
            "averageOrderValue": round(average_order, 2),
            "totalTax": round(total_tax, 2),
            "totalServiceCharge": round(total_service_charge, 2),
        },
    }


# ---------------- CATEGORIES ----------------
@router.get("/categories")
def list_categories(request):
    require_any_permission(request, [("menu", "read"), ("pos", "read"), ("orders", "read")])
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
    require_permission(request, "menu", "create")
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
    require_permission(request, "menu", "update")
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
    require_permission(request, "menu", "delete")
    db = get_db()
    biz_oid = _biz_oid(request)
    cat_oid = parse_object_id(category_id, "categoryId")
    result = db.categories.delete_one({"_id": cat_oid, "businessId": biz_oid})
    if result.deleted_count == 0:
        raise HttpError(404, "Category not found")
    return {"ok": True}


# ---------------- MENU ITEMS ----------------
@router.get("/menu-items")
def list_menu_items(request, categoryId: str | None = None, barcode: str | None = None):
    require_any_permission(request, [("menu", "read"), ("pos", "read"), ("orders", "read")])
    db = get_db()
    biz_oid = _biz_oid(request)
    query: dict = {"businessId": biz_oid}
    if categoryId:
        query["categoryId"] = parse_object_id(categoryId, "categoryId")
    if barcode and barcode.strip():
        code = barcode.strip()
        query["$or"] = [
            {"barcode": code},
            {"sku": code},
            {"variants.barcode": code},
            {"variants.sku": code},
        ]
    items = list(db.menuitems.find(query).sort("createdAt", DESCENDING))
    return {"items": [_serialize_menu_item(m) for m in items]}


@router.post("/menu-items", response={201: dict})
def create_menu_item(request, payload: MenuItemIn):
    require_permission(request, "menu", "create")
    db = get_db()
    biz_oid = _biz_oid(request)
    cat_oid = parse_object_id(payload.categoryId, "categoryId")
    now = now_utc()

    doc = {
        "_id": ObjectId(),
        "businessId": biz_oid,
        "categoryId": cat_oid,
        "name": payload.name.strip(),
        "description": _clean_opt_str(payload.description),
        "price": payload.price,
        "taxRate": payload.taxRate,
        "isVeg": payload.isVeg,
        "inStock": payload.inStock,
        "brand": _clean_opt_str(payload.brand),
        "sku": _clean_opt_str(payload.sku),
        "barcode": _clean_opt_str(payload.barcode),
        "hsnCode": _clean_opt_str(payload.hsnCode),
        "mrp": payload.mrp,
        "costPrice": payload.costPrice,
        "trackInventory": payload.trackInventory,
        "stockQty": payload.stockQty,
        "variants": [_normalize_variant(v.model_dump()) for v in payload.variants],
        "createdAt": now,
        "updatedAt": now,
    }
    db.menuitems.insert_one(doc)
    return Status(201, {"item": _serialize_menu_item(doc)})


@router.patch("/menu-items/{item_id}")
def update_menu_item(request, item_id: str, payload: MenuItemPatchIn):
    require_permission(request, "menu", "update")
    db = get_db()
    biz_oid = _biz_oid(request)
    item_oid = parse_object_id(item_id, "itemId")
    updates = payload.model_dump(exclude_unset=True)
    if "categoryId" in updates and updates["categoryId"] is not None:
        updates["categoryId"] = parse_object_id(updates["categoryId"], "categoryId")
    if "name" in updates and updates["name"] is not None:
        updates["name"] = updates["name"].strip()
    for field_name in ("description", "brand", "sku", "barcode", "hsnCode"):
        if field_name in updates:
            updates[field_name] = _clean_opt_str(updates[field_name])
    if "variants" in updates and updates["variants"] is not None:
        updates["variants"] = [_normalize_variant(v) for v in updates["variants"]]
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
    require_permission(request, "menu", "update")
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
    require_permission(request, "menu", "delete")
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
    require_any_permission(request, [("tables", "read"), ("pos", "read"), ("orders", "read")])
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
    require_permission(request, "tables", "create")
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
    require_permission(request, "tables", "delete")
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
    require_any_permission(request, [("tables", "read"), ("pos", "read"), ("orders", "read")])
    db = get_db()
    biz_oid = _biz_oid(request)
    query: dict = {"businessId": biz_oid}
    if areaId:
        query["areaId"] = parse_object_id(areaId, "areaId")
    tables = list(db.diningtables.find(query).sort("tableNumber", ASCENDING))
    return {"tables": [_serialize_table(t) for t in tables]}


@router.post("/tables", response={201: dict})
def create_table(request, payload: TableIn):
    require_permission(request, "tables", "create")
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
    require_permission(request, "tables", "update")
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
    require_permission(request, "tables", "delete")
    db = get_db()
    biz_oid = _biz_oid(request)
    table_oid = parse_object_id(table_id, "tableId")
    result = db.diningtables.delete_one({"_id": table_oid, "businessId": biz_oid})
    if result.deleted_count == 0:
        raise HttpError(404, "Table not found")
    return {"ok": True}


# ---------------- SETTINGS ----------------
@router.get("/settings")
def get_settings(request):
    require_any_permission(request, [("settings", "read"), ("pos", "read"), ("orders", "read")])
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
    require_permission(request, "settings", "update")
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
