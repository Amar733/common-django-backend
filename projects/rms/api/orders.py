from bson import ObjectId
from ninja import Router, Status
from ninja.errors import HttpError
from pymongo import ASCENDING, DESCENDING, ReturnDocument

from projects.rms.schemas.orders import (
    CreateOrderIn,
    KotStatusIn,
    SettleOrderIn,
    UpdateOrderIn,
)
from projects.rms.core.auth import TenantAuth
from projects.rms.core.db import get_db, get_next_order_sequence
from projects.rms.core.modules import resolve_business_modules
from projects.rms.core.permissions import require_any_permission, require_permission
from projects.rms.core.utils import now_utc, parse_object_id

router = Router(auth=TenantAuth(), tags=["Orders & KDS"])


def _biz_oid(request) -> ObjectId:
    return parse_object_id(request.auth.businessId, "businessId")


def _serialize_order(o: dict) -> dict:
    return {
        "id": str(o["_id"]),
        "orderNumber": o["orderNumber"],
        "orderType": o.get("orderType", "DINE_IN"),
        "status": o["status"],
        "tableId": str(o["tableId"]) if o.get("tableId") else None,
        "customerId": str(o["customerId"]) if o.get("customerId") else None,
        "customerName": o.get("customerName"),
        "customerPhone": o.get("customerPhone"),
        "items": [
            {
                "id": str(i["_id"]),
                "menuItemId": str(i["menuItemId"]),
                "name": i["name"],
                "variantName": i.get("variantName"),
                "sku": i.get("sku"),
                "barcode": i.get("barcode"),
                "quantity": i["quantity"],
                "unitPrice": i["unitPrice"],
                "taxRate": i.get("taxRate"),
                "notes": i.get("notes"),
                "kotStatus": i.get("kotStatus", "PENDING"),
            }
            for i in o.get("items", [])
        ],
        "subtotal": o["subtotal"],
        "discountAmount": o.get("discountAmount", 0),
        "taxAmount": o.get("taxAmount", 0),
        "totalAmount": o["totalAmount"],
        "deliveryDate": o.get("deliveryDate"),
        "deliveryTime": o.get("deliveryTime"),
        "payments": o.get("payments", []),
        "createdAt": o.get("createdAt"),
        "closedAt": o.get("closedAt"),
    }


@router.get("/orders")
def list_orders(request, status: str | None = None):
    require_any_permission(request, [("orders", "read"), ("salesHistory", "read")])
    db = get_db()
    biz_oid = _biz_oid(request)
    query: dict = {"businessId": biz_oid}
    if status:
        query["status"] = status

    orders = list(db.orders.find(query).sort("createdAt", DESCENDING).limit(100))
    return {"orders": [_serialize_order(o) for o in orders]}


@router.get("/orders/{order_id}")
def get_order(request, order_id: str):
    require_any_permission(request, [("orders", "read"), ("salesHistory", "read")])
    db = get_db()
    biz_oid = _biz_oid(request)
    order_oid = parse_object_id(order_id, "orderId")
    order = db.orders.find_one({"_id": order_oid, "businessId": biz_oid})
    if not order:
        raise HttpError(404, "Order not found")
    return {"order": _serialize_order(order)}


@router.post("/orders", response={201: dict})
def create_order(request, payload: CreateOrderIn):
    require_any_permission(request, [("orders", "create"), ("pos", "create")])
    db = get_db()
    biz_oid = _biz_oid(request)

    outlet = (
        db.outlets.find_one({"_id": parse_object_id(request.auth.outletId, "outletId")})
        if request.auth.outletId
        else db.outlets.find_one({"businessId": biz_oid})
    )
    if not outlet:
        raise HttpError(400, "Outlet not found")

    business = db.businesses.find_one({"_id": biz_oid}, {"businessType": 1, "modules": 1})
    modules = resolve_business_modules(business)
    kds_enabled = bool(modules.get("kds", True))
    tables_enabled = bool(modules.get("tables", True))
    item_level_tax = bool(modules.get("itemLevelTax", True))

    outlet_tax_rate = float(outlet.get("taxRate", 5))
    menu_oids = [parse_object_id(item.menuItemId, "menuItemId") for item in payload.items]
    db_menu_items = list(
        db.menuitems.find({"_id": {"$in": menu_oids}, "businessId": biz_oid})
    )
    menu_map = {str(m["_id"]): m for m in db_menu_items}

    verified_items = []
    stock_deductions: list[dict] = []
    requested_by_key: dict[tuple[str, str | None], int] = {}
    for item in payload.items:
        db_item = menu_map.get(item.menuItemId)
        if not db_item:
            raise HttpError(400, f"Menu item not found: {item.name}")
        if not db_item.get("inStock", True):
            raise HttpError(400, f"{db_item['name']} is currently out of stock")

        variant_delta = 0.0
        matched_variant = None
        if item.variantName:
            for variant in db_item.get("variants", []):
                if variant.get("name") == item.variantName:
                    matched_variant = variant
                    variant_delta = float(variant.get("priceDelta", 0))
                    break

        if db_item.get("trackInventory"):
            if matched_variant is not None and matched_variant.get("stockQty") is not None:
                key = (str(db_item["_id"]), matched_variant["name"])
                new_requested = requested_by_key.get(key, 0) + item.quantity
                available = float(matched_variant["stockQty"])
                if new_requested > available:
                    raise HttpError(
                        400,
                        f"Insufficient stock for {db_item['name']} ({matched_variant['name']})",
                    )
                requested_by_key[key] = new_requested
                stock_deductions.append(
                    {
                        "menuItemId": db_item["_id"],
                        "variantName": matched_variant["name"],
                        "quantity": item.quantity,
                        "mode": "variant",
                    }
                )
            elif db_item.get("stockQty") is not None:
                key = (str(db_item["_id"]), None)
                new_requested = requested_by_key.get(key, 0) + item.quantity
                available = float(db_item["stockQty"])
                if new_requested > available:
                    raise HttpError(
                        400,
                        f"Insufficient stock for {db_item['name']}",
                    )
                requested_by_key[key] = new_requested
                stock_deductions.append(
                    {
                        "menuItemId": db_item["_id"],
                        "variantName": None,
                        "quantity": item.quantity,
                        "mode": "item",
                    }
                )

        unit_price = max(0.0, float(db_item["price"]) + variant_delta)
        line_tax_rate = (
            float(db_item["taxRate"])
            if item_level_tax and db_item.get("taxRate") is not None
            else outlet_tax_rate
        )
        line_sku = (
            (matched_variant.get("sku") if matched_variant else None)
            or db_item.get("sku")
        )
        line_barcode = (
            (matched_variant.get("barcode") if matched_variant else None)
            or db_item.get("barcode")
        )
        verified_items.append(
            {
                "_id": ObjectId(),
                "menuItemId": db_item["_id"],
                "name": db_item["name"],
                "variantName": item.variantName,
                "sku": line_sku,
                "barcode": line_barcode,
                "quantity": item.quantity,
                "unitPrice": unit_price,
                "taxRate": line_tax_rate,
                "notes": item.notes,
                "kotStatus": "PENDING" if kds_enabled else "NONE",
            }
        )

    table_oid = None
    if payload.tableId:
        if not tables_enabled:
            raise HttpError(400, "Tables are disabled for this business")
        table_oid = parse_object_id(payload.tableId, "tableId")
        if not db.diningtables.find_one({"_id": table_oid, "businessId": biz_oid}, {"_id": 1}):
            raise HttpError(400, "Selected table not found")

    customer_oid = None
    customer_name = None
    customer_phone = None
    if payload.customerId:
        customer_oid = parse_object_id(payload.customerId, "customerId")
        customer_doc = db.customers.find_one(
            {"_id": customer_oid, "businessId": biz_oid},
            {"name": 1, "phone": 1},
        )
        if not customer_doc:
            raise HttpError(404, "Selected customer not found")
        customer_name = customer_doc.get("name")
        customer_phone = customer_doc.get("phone")

    subtotal = sum(i["unitPrice"] * i["quantity"] for i in verified_items)
    taxable = max(0.0, subtotal - payload.discountAmount)
    discount_ratio = (taxable / subtotal) if subtotal > 0 else 0.0
    if item_level_tax:
        tax_amount = round(
            sum(
                (i["unitPrice"] * i["quantity"] * discount_ratio * i["taxRate"]) / 100.0
                for i in verified_items
            ),
            2,
        )
    else:
        tax_amount = round((taxable * outlet_tax_rate) / 100.0, 2)
    total_amount = round(taxable + tax_amount, 2)

    prefix = outlet.get("invoicePrefix") or "INV"
    seq = get_next_order_sequence(db, outlet["_id"])
    order_number = f"{prefix}-{seq:04d}"
    while db.orders.find_one({"outletId": outlet["_id"], "orderNumber": order_number}, {"_id": 1}):
        seq = get_next_order_sequence(db, outlet["_id"])
        order_number = f"{prefix}-{seq:04d}"

    now = now_utc()
    order_doc = {
        "_id": ObjectId(),
        "businessId": biz_oid,
        "outletId": outlet["_id"],
        "tableId": table_oid,
        "customerId": customer_oid,
        "customerName": customer_name,
        "customerPhone": customer_phone,
        "createdById": parse_object_id(request.auth.userId, "userId"),
        "orderNumber": order_number,
        "orderType": payload.orderType,
        "status": "KOT_SENT" if kds_enabled else "OPEN",
        "items": verified_items,
        "subtotal": subtotal,
        "discountAmount": payload.discountAmount,
        "taxAmount": tax_amount,
        "totalAmount": total_amount,
        "deliveryDate": payload.deliveryDate,
        "deliveryTime": payload.deliveryTime,
        "payments": [],
        "closedAt": None,
        "createdAt": now,
        "updatedAt": now,
    }
    db.orders.insert_one(order_doc)

    # Auto-deduct tracked product/variant stock and record SALE movements.
    touched_item_ids: set[ObjectId] = set()
    for ded in stock_deductions:
        qty = float(ded["quantity"])
        if ded["mode"] == "variant":
            db.menuitems.update_one(
                {
                    "_id": ded["menuItemId"],
                    "businessId": biz_oid,
                    "variants.name": ded["variantName"],
                },
                {
                    "$inc": {"variants.$.stockQty": -qty},
                    "$set": {"updatedAt": now},
                },
            )
        else:
            db.menuitems.update_one(
                {"_id": ded["menuItemId"], "businessId": biz_oid},
                {"$inc": {"stockQty": -qty}, "$set": {"updatedAt": now}},
            )
        touched_item_ids.add(ded["menuItemId"])
        db.stockmovements.insert_one(
            {
                "_id": ObjectId(),
                "businessId": biz_oid,
                "menuItemId": ded["menuItemId"],
                "variantName": ded["variantName"],
                "orderId": order_doc["_id"],
                "orderNumber": order_number,
                "type": "SALE",
                "quantity": -qty,
                "notes": f"Sale {order_number}",
                "createdAt": now,
            }
        )

    for item_oid in touched_item_ids:
        updated_item = db.menuitems.find_one({"_id": item_oid, "businessId": biz_oid})
        if not updated_item or not updated_item.get("trackInventory"):
            continue
        variants = updated_item.get("variants") or []
        variant_stocks = [
            float(v["stockQty"]) for v in variants if v.get("stockQty") is not None
        ]
        remaining = (
            sum(variant_stocks)
            if variants and variant_stocks
            else float(updated_item.get("stockQty") or 0)
        )
        if remaining <= 0 and updated_item.get("inStock", True):
            db.menuitems.update_one(
                {"_id": item_oid, "businessId": biz_oid},
                {"$set": {"inStock": False, "updatedAt": now}},
            )

    if table_oid:
        db.diningtables.update_one(
            {"_id": table_oid, "businessId": biz_oid},
            {
                "$set": {
                    "status": "OCCUPIED",
                    "activeOrderId": order_doc["_id"],
                    "updatedAt": now,
                }
            },
        )

    return Status(201, {"order": _serialize_order(order_doc)})


@router.post("/orders/{order_id}/settle")
def settle_order(request, order_id: str, payload: SettleOrderIn):
    require_any_permission(request, [("orders", "update"), ("pos", "create")])
    db = get_db()
    biz_oid = _biz_oid(request)
    order_oid = parse_object_id(order_id, "orderId")

    order = db.orders.find_one({"_id": order_oid, "businessId": biz_oid})
    if not order:
        raise HttpError(404, "Order not found")

    if order["status"] in ("PAID", "CANCELLED"):
        raise HttpError(400, f"Order is already {order['status'].lower()}")

    paid_total = sum(p.amount for p in payload.payments)
    if paid_total + 0.01 < float(order["totalAmount"]):
        raise HttpError(400, "Payment amount is less than order total")

    now = now_utc()
    payments_docs = [
        {
            "method": p.method,
            "amount": p.amount,
            "reference": p.reference,
            "paidAt": now,
        }
        for p in payload.payments
    ]

    db.orders.update_one(
        {"_id": order_oid, "businessId": biz_oid},
        {
            "$set": {
                "payments": payments_docs,
                "status": "PAID",
                "closedAt": now,
                "updatedAt": now,
            }
        },
    )

    if order.get("tableId"):
        db.diningtables.update_one(
            {"_id": order["tableId"], "businessId": biz_oid},
            {"$set": {"status": "AVAILABLE", "activeOrderId": None, "updatedAt": now}},
        )

    if order.get("customerId"):
        db.customers.update_one(
            {"_id": order["customerId"], "businessId": biz_oid},
            {
                "$inc": {
                    "totalVisits": 1,
                    "totalSpent": round(float(order["totalAmount"]), 2),
                },
                "$set": {"updatedAt": now},
            },
        )

    return {"ok": True, "status": "PAID", "orderNumber": order["orderNumber"]}


def _recalculate_order_totals(
    items: list[dict],
    discount_amount: float,
    outlet_tax_rate: float,
    item_level_tax: bool,
) -> tuple[float, float, float]:
    subtotal = sum(float(i["unitPrice"]) * int(i["quantity"]) for i in items)
    taxable = max(0.0, subtotal - discount_amount)
    discount_ratio = (taxable / subtotal) if subtotal > 0 else 0.0
    if item_level_tax:
        tax_amount = round(
            sum(
                (
                    float(i["unitPrice"])
                    * int(i["quantity"])
                    * discount_ratio
                    * float(i.get("taxRate", outlet_tax_rate))
                )
                / 100.0
                for i in items
            ),
            2,
        )
    else:
        tax_amount = round((taxable * outlet_tax_rate) / 100.0, 2)
    total_amount = round(taxable + tax_amount, 2)
    return subtotal, tax_amount, total_amount


def _sync_item_in_stock(db, biz_oid: ObjectId, item_oid: ObjectId, now, *, allow_restock: bool = False) -> None:
    updated_item = db.menuitems.find_one({"_id": item_oid, "businessId": biz_oid})
    if not updated_item or not updated_item.get("trackInventory"):
        return
    variants = updated_item.get("variants") or []
    variant_stocks = [
        float(v["stockQty"]) for v in variants if v.get("stockQty") is not None
    ]
    remaining = (
        sum(variant_stocks)
        if variants and variant_stocks
        else float(updated_item.get("stockQty") or 0)
    )
    if remaining <= 0 and updated_item.get("inStock", True):
        db.menuitems.update_one(
            {"_id": item_oid, "businessId": biz_oid},
            {"$set": {"inStock": False, "updatedAt": now}},
        )
    elif allow_restock and remaining > 0 and not updated_item.get("inStock", True):
        db.menuitems.update_one(
            {"_id": item_oid, "businessId": biz_oid},
            {"$set": {"inStock": True, "updatedAt": now}},
        )


def _restore_order_stock(db, biz_oid: ObjectId, order_oid: ObjectId, now) -> set[ObjectId]:
    movements = list(
        db.stockmovements.find(
            {"businessId": biz_oid, "orderId": order_oid, "type": "SALE"}
        )
    )
    touched_item_ids: set[ObjectId] = set()
    for mov in movements:
        menu_item_id = mov.get("menuItemId")
        if not menu_item_id:
            continue
        restore_qty = abs(float(mov.get("quantity", 0)))
        if restore_qty <= 0:
            continue
        variant_name = mov.get("variantName")
        if variant_name:
            db.menuitems.update_one(
                {
                    "_id": menu_item_id,
                    "businessId": biz_oid,
                    "variants.name": variant_name,
                },
                {
                    "$inc": {"variants.$.stockQty": restore_qty},
                    "$set": {"updatedAt": now},
                },
            )
        else:
            db.menuitems.update_one(
                {"_id": menu_item_id, "businessId": biz_oid},
                {"$inc": {"stockQty": restore_qty}, "$set": {"updatedAt": now}},
            )
        touched_item_ids.add(menu_item_id)

    if movements:
        db.stockmovements.delete_many(
            {"businessId": biz_oid, "orderId": order_oid, "type": "SALE"}
        )
    return touched_item_ids


def _apply_stock_deductions(
    db,
    biz_oid: ObjectId,
    order_oid: ObjectId,
    order_number: str,
    stock_deductions: list[dict],
    now,
) -> set[ObjectId]:
    touched_item_ids: set[ObjectId] = set()
    for ded in stock_deductions:
        qty = float(ded["quantity"])
        if ded["mode"] == "variant":
            db.menuitems.update_one(
                {
                    "_id": ded["menuItemId"],
                    "businessId": biz_oid,
                    "variants.name": ded["variantName"],
                },
                {
                    "$inc": {"variants.$.stockQty": -qty},
                    "$set": {"updatedAt": now},
                },
            )
        else:
            db.menuitems.update_one(
                {"_id": ded["menuItemId"], "businessId": biz_oid},
                {"$inc": {"stockQty": -qty}, "$set": {"updatedAt": now}},
            )
        touched_item_ids.add(ded["menuItemId"])
        db.stockmovements.insert_one(
            {
                "_id": ObjectId(),
                "businessId": biz_oid,
                "menuItemId": ded["menuItemId"],
                "variantName": ded["variantName"],
                "orderId": order_oid,
                "orderNumber": order_number,
                "type": "SALE",
                "quantity": -qty,
                "notes": f"Sale {order_number}",
                "createdAt": now,
            }
        )
    return touched_item_ids


def _adjust_customer_stats(
    db,
    biz_oid: ObjectId,
    customer_id: ObjectId | None,
    visits_delta: int,
    spent_delta: float,
    now,
) -> None:
    if not customer_id or (visits_delta == 0 and abs(spent_delta) < 0.001):
        return
    customer = db.customers.find_one(
        {"_id": customer_id, "businessId": biz_oid},
        {"totalVisits": 1, "totalSpent": 1},
    )
    if not customer:
        return
    new_visits = max(0, int(customer.get("totalVisits", 0)) + visits_delta)
    new_spent = max(0.0, round(float(customer.get("totalSpent", 0)) + spent_delta, 2))
    db.customers.update_one(
        {"_id": customer_id, "businessId": biz_oid},
        {"$set": {"totalVisits": new_visits, "totalSpent": new_spent, "updatedAt": now}},
    )


@router.patch("/orders/{order_id}")
def update_order(request, order_id: str, payload: UpdateOrderIn):
    require_permission(request, "orders", "update")
    db = get_db()
    biz_oid = _biz_oid(request)
    order_oid = parse_object_id(order_id, "orderId")

    order = db.orders.find_one({"_id": order_oid, "businessId": biz_oid})
    if not order:
        raise HttpError(404, "Order not found")

    outlet = db.outlets.find_one({"_id": order["outletId"]}) or db.outlets.find_one(
        {"businessId": biz_oid}
    )
    if not outlet:
        raise HttpError(400, "Outlet not found")

    business = db.businesses.find_one({"_id": biz_oid}, {"businessType": 1, "modules": 1})
    modules = resolve_business_modules(business)
    kds_enabled = bool(modules.get("kds", True))
    tables_enabled = bool(modules.get("tables", True))
    item_level_tax = bool(modules.get("itemLevelTax", True))
    outlet_tax_rate = float(outlet.get("taxRate", 5))

    fields_set = payload.model_fields_set
    updates: dict = {}

    new_order_type = order.get("orderType", "DINE_IN")
    if "orderType" in fields_set and payload.orderType is not None:
        new_order_type = payload.orderType
        updates["orderType"] = new_order_type

    old_table_oid = order.get("tableId")
    new_table_oid = old_table_oid
    if "tableId" in fields_set:
        raw_table = (payload.tableId or "").strip()
        if not raw_table:
            new_table_oid = None
        else:
            if not tables_enabled:
                raise HttpError(400, "Tables are disabled for this business")
            new_table_oid = parse_object_id(raw_table, "tableId")
            if not db.diningtables.find_one(
                {"_id": new_table_oid, "businessId": biz_oid}, {"_id": 1}
            ):
                raise HttpError(400, "Selected table not found")
        updates["tableId"] = new_table_oid
    elif new_order_type != "DINE_IN" and old_table_oid is not None:
        new_table_oid = None
        updates["tableId"] = None

    old_customer_oid = order.get("customerId")
    new_customer_oid = old_customer_oid
    if "customerId" in fields_set:
        raw_cust = (payload.customerId or "").strip()
        if not raw_cust:
            new_customer_oid = None
            updates["customerId"] = None
            updates["customerName"] = None
            updates["customerPhone"] = None
        else:
            new_customer_oid = parse_object_id(raw_cust, "customerId")
            customer_doc = db.customers.find_one(
                {"_id": new_customer_oid, "businessId": biz_oid},
                {"name": 1, "phone": 1},
            )
            if not customer_doc:
                raise HttpError(404, "Selected customer not found")
            updates["customerId"] = new_customer_oid
            updates["customerName"] = customer_doc.get("name")
            updates["customerPhone"] = customer_doc.get("phone")

    if "deliveryDate" in fields_set:
        updates["deliveryDate"] = payload.deliveryDate
    if "deliveryTime" in fields_set:
        updates["deliveryTime"] = payload.deliveryTime

    new_discount = float(order.get("discountAmount", 0))
    if "discountAmount" in fields_set and payload.discountAmount is not None:
        new_discount = float(payload.discountAmount)
        updates["discountAmount"] = new_discount

    items_changed = False
    new_items = order.get("items", [])
    stock_deductions: list[dict] = []
    if "items" in fields_set and payload.items is not None:
        items_changed = True
        menu_oids = [parse_object_id(item.menuItemId, "menuItemId") for item in payload.items]
        db_menu_items = list(
            db.menuitems.find({"_id": {"$in": menu_oids}, "businessId": biz_oid})
        )
        menu_map = {str(m["_id"]): m for m in db_menu_items}

        existing_item_map = {
            (str(i["menuItemId"]), i.get("variantName")): i
            for i in order.get("items", [])
        }
        existing_movements = list(
            db.stockmovements.find(
                {"businessId": biz_oid, "orderId": order_oid, "type": "SALE"}
            )
        )
        held_stock: dict[tuple[str, str | None], float] = {}
        for mov in existing_movements:
            if not mov.get("menuItemId"):
                continue
            key = (str(mov["menuItemId"]), mov.get("variantName"))
            held_stock[key] = held_stock.get(key, 0.0) + abs(float(mov.get("quantity", 0)))

        verified_items = []
        requested_by_key: dict[tuple[str, str | None], int] = {}
        for item in payload.items:
            db_item = menu_map.get(item.menuItemId)
            if not db_item:
                raise HttpError(400, f"Menu item not found: {item.name}")

            existing_key = (item.menuItemId, item.variantName)
            was_in_order = existing_key in existing_item_map
            if not was_in_order and not db_item.get("inStock", True):
                raise HttpError(400, f"{db_item['name']} is currently out of stock")

            variant_delta = 0.0
            matched_variant = None
            if item.variantName:
                for variant in db_item.get("variants", []):
                    if variant.get("name") == item.variantName:
                        matched_variant = variant
                        variant_delta = float(variant.get("priceDelta", 0))
                        break

            if db_item.get("trackInventory"):
                if matched_variant is not None and matched_variant.get("stockQty") is not None:
                    key = (str(db_item["_id"]), matched_variant["name"])
                    new_requested = requested_by_key.get(key, 0) + item.quantity
                    available = float(matched_variant["stockQty"]) + held_stock.get(key, 0.0)
                    if new_requested > available:
                        raise HttpError(
                            400,
                            f"Insufficient stock for {db_item['name']} ({matched_variant['name']})",
                        )
                    requested_by_key[key] = new_requested
                    stock_deductions.append(
                        {
                            "menuItemId": db_item["_id"],
                            "variantName": matched_variant["name"],
                            "quantity": item.quantity,
                            "mode": "variant",
                        }
                    )
                elif db_item.get("stockQty") is not None:
                    key = (str(db_item["_id"]), None)
                    new_requested = requested_by_key.get(key, 0) + item.quantity
                    available = float(db_item["stockQty"]) + held_stock.get(key, 0.0)
                    if new_requested > available:
                        raise HttpError(
                            400,
                            f"Insufficient stock for {db_item['name']}",
                        )
                    requested_by_key[key] = new_requested
                    stock_deductions.append(
                        {
                            "menuItemId": db_item["_id"],
                            "variantName": None,
                            "quantity": item.quantity,
                            "mode": "item",
                        }
                    )

            unit_price = max(0.0, float(db_item["price"]) + variant_delta)
            line_tax_rate = (
                float(db_item["taxRate"])
                if item_level_tax and db_item.get("taxRate") is not None
                else outlet_tax_rate
            )
            line_sku = (
                (matched_variant.get("sku") if matched_variant else None)
                or db_item.get("sku")
            )
            line_barcode = (
                (matched_variant.get("barcode") if matched_variant else None)
                or db_item.get("barcode")
            )
            prev_item = existing_item_map.get(existing_key)
            verified_items.append(
                {
                    "_id": prev_item["_id"] if prev_item else ObjectId(),
                    "menuItemId": db_item["_id"],
                    "name": db_item["name"],
                    "variantName": item.variantName,
                    "sku": line_sku,
                    "barcode": line_barcode,
                    "quantity": item.quantity,
                    "unitPrice": unit_price,
                    "taxRate": line_tax_rate,
                    "notes": item.notes,
                    "kotStatus": (
                        prev_item.get("kotStatus", "PENDING" if kds_enabled else "NONE")
                        if prev_item
                        else ("PENDING" if kds_enabled else "NONE")
                    ),
                }
            )

        new_items = verified_items
        updates["items"] = new_items

    subtotal, tax_amount, total_amount = _recalculate_order_totals(
        new_items, new_discount, outlet_tax_rate, item_level_tax
    )
    old_total = float(order.get("totalAmount", 0))
    if items_changed or "discountAmount" in fields_set:
        updates["subtotal"] = subtotal
        updates["taxAmount"] = tax_amount
        updates["totalAmount"] = total_amount

    now = now_utc()

    if order["status"] == "PAID":
        existing_payments = order.get("payments") or []
        if "paymentMethod" in fields_set and payload.paymentMethod is not None:
            ref = existing_payments[0].get("reference") if existing_payments else None
            paid_at = (
                existing_payments[0].get("paidAt", order.get("closedAt") or now)
                if existing_payments
                else (order.get("closedAt") or now)
            )
            updates["payments"] = [
                {
                    "method": payload.paymentMethod,
                    "amount": total_amount,
                    "reference": ref,
                    "paidAt": paid_at,
                }
            ]
        elif len(existing_payments) == 1 and abs(total_amount - old_total) > 0.001:
            updates["payments"] = [{**existing_payments[0], "amount": total_amount}]

    if items_changed:
        restored_ids = _restore_order_stock(db, biz_oid, order_oid, now)
        deducted_ids = _apply_stock_deductions(
            db, biz_oid, order_oid, order["orderNumber"], stock_deductions, now
        )
        for item_oid in restored_ids | deducted_ids:
            _sync_item_in_stock(
                db,
                biz_oid,
                item_oid,
                now,
                allow_restock=item_oid in restored_ids,
            )

    if order["status"] not in ("PAID", "CANCELLED") and old_table_oid != new_table_oid:
        if old_table_oid:
            db.diningtables.update_one(
                {"_id": old_table_oid, "businessId": biz_oid, "activeOrderId": order_oid},
                {"$set": {"status": "AVAILABLE", "activeOrderId": None, "updatedAt": now}},
            )
        if new_table_oid:
            db.diningtables.update_one(
                {"_id": new_table_oid, "businessId": biz_oid},
                {"$set": {"status": "OCCUPIED", "activeOrderId": order_oid, "updatedAt": now}},
            )

    if order["status"] == "PAID":
        if old_customer_oid != new_customer_oid:
            _adjust_customer_stats(db, biz_oid, old_customer_oid, -1, -old_total, now)
            _adjust_customer_stats(db, biz_oid, new_customer_oid, 1, total_amount, now)
        elif old_customer_oid and abs(total_amount - old_total) > 0.001:
            _adjust_customer_stats(
                db, biz_oid, old_customer_oid, 0, total_amount - old_total, now
            )

    updates["updatedAt"] = now
    updated_order = db.orders.find_one_and_update(
        {"_id": order_oid, "businessId": biz_oid},
        {"$set": updates},
        return_document=ReturnDocument.AFTER,
    )
    return {"order": _serialize_order(updated_order)}


@router.delete("/orders/{order_id}")
def delete_order(request, order_id: str):
    require_permission(request, "orders", "delete")
    db = get_db()
    biz_oid = _biz_oid(request)
    order_oid = parse_object_id(order_id, "orderId")

    order = db.orders.find_one({"_id": order_oid, "businessId": biz_oid})
    if not order:
        raise HttpError(404, "Order not found")

    now = now_utc()
    restored_ids = _restore_order_stock(db, biz_oid, order_oid, now)
    for item_oid in restored_ids:
        _sync_item_in_stock(db, biz_oid, item_oid, now, allow_restock=True)

    if order["status"] == "PAID" and order.get("customerId"):
        _adjust_customer_stats(
            db,
            biz_oid,
            order["customerId"],
            -1,
            -float(order.get("totalAmount", 0)),
            now,
        )

    if order.get("tableId"):
        db.diningtables.update_one(
            {"_id": order["tableId"], "businessId": biz_oid, "activeOrderId": order_oid},
            {"$set": {"status": "AVAILABLE", "activeOrderId": None, "updatedAt": now}},
        )

    db.orders.delete_one({"_id": order_oid, "businessId": biz_oid})
    return {"ok": True, "id": str(order_oid), "orderNumber": order["orderNumber"]}


@router.patch("/orders/{order_id}/cancel")
def cancel_order(request, order_id: str):
    require_permission(request, "orders", "update")
    db = get_db()
    biz_oid = _biz_oid(request)
    order_oid = parse_object_id(order_id, "orderId")
    now = now_utc()

    order = db.orders.find_one_and_update(
        {"_id": order_oid, "businessId": biz_oid},
        {"$set": {"status": "CANCELLED", "closedAt": now, "updatedAt": now}},
        return_document=ReturnDocument.AFTER,
    )
    if not order:
        raise HttpError(404, "Order not found")

    if order.get("tableId"):
        db.diningtables.update_one(
            {"_id": order["tableId"], "businessId": biz_oid},
            {"$set": {"status": "AVAILABLE", "activeOrderId": None, "updatedAt": now}},
        )

    return {"ok": True, "status": order["status"]}


@router.get("/kds")
def list_kds_tickets(request):
    require_permission(request, "kds", "read")
    db = get_db()
    biz_oid = _biz_oid(request)
    business = db.businesses.find_one({"_id": biz_oid}, {"businessType": 1, "modules": 1})
    if not resolve_business_modules(business).get("kds", True):
        return {"tickets": []}
    active_kot_statuses = ("PENDING", "PREPARING", "READY")

    orders = list(
        db.orders.find(
            {
                "businessId": biz_oid,
                "status": {"$in": ["OPEN", "KOT_SENT", "BILLED"]},
                "items.kotStatus": {"$in": list(active_kot_statuses)},
            }
        ).sort("createdAt", ASCENDING)
    )

    return {
        "tickets": [
            {
                "id": str(o["_id"]),
                "orderNumber": o["orderNumber"],
                "orderType": o.get("orderType", "DINE_IN"),
                "createdAt": o.get("createdAt"),
                "items": [
                    {
                        "id": str(i["_id"]),
                        "name": i["name"],
                        "quantity": i["quantity"],
                        "notes": i.get("notes"),
                        "kotStatus": i.get("kotStatus", "PENDING"),
                    }
                    for i in o.get("items", [])
                    if i.get("kotStatus") in active_kot_statuses
                ],
            }
            for o in orders
        ]
    }


@router.patch("/kds/{order_id}/items/{item_id}")
def update_kds_item_status(request, order_id: str, item_id: str, payload: KotStatusIn):
    require_permission(request, "kds", "update")
    db = get_db()
    biz_oid = _biz_oid(request)
    order_oid = parse_object_id(order_id, "orderId")
    item_oid = parse_object_id(item_id, "itemId")

    order = db.orders.find_one_and_update(
        {
            "_id": order_oid,
            "businessId": biz_oid,
            "items._id": item_oid,
        },
        {"$set": {"items.$.kotStatus": payload.kotStatus, "updatedAt": now_utc()}},
        return_document=ReturnDocument.AFTER,
    )
    if not order:
        raise HttpError(404, "Order or item not found")

    return {"ok": True, "kotStatus": payload.kotStatus}
