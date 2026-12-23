import os
from bson import ObjectId
from django.core.management.base import BaseCommand
from pymongo import ReturnDocument

from projects.rms.core.db import get_db
from projects.rms.core.utils import hash_password, now_utc


def _seed_tenant_data(db, business: dict, outlet: dict, creator_user: dict | None) -> None:
    business_id = business["_id"]
    outlet_id = outlet["_id"]
    prefix = outlet.get("invoicePrefix") or "INV"
    tax_rate = float(outlet.get("taxRate", 5))
    now = now_utc()

    # Floor Areas
    area_names = ["Main Dining", "Rooftop Patio"]
    areas: dict[str, ObjectId] = {}
    for name in area_names:
        area = db.floorareas.find_one({"businessId": business_id, "name": name})
        if not area:
            area = {
                "_id": ObjectId(),
                "businessId": business_id,
                "outletId": outlet_id,
                "name": name,
                "createdAt": now,
                "updatedAt": now,
            }
            db.floorareas.insert_one(area)
        areas[name] = area["_id"]

    # Dining Tables
    tables_spec = [
        {"area": "Main Dining", "tableNumber": "T1", "capacity": 4, "status": "AVAILABLE"},
        {"area": "Main Dining", "tableNumber": "T2", "capacity": 4, "status": "AVAILABLE"},
        {"area": "Main Dining", "tableNumber": "T3", "capacity": 6, "status": "AVAILABLE"},
        {"area": "Main Dining", "tableNumber": "T4", "capacity": 2, "status": "RESERVED"},
        {"area": "Rooftop Patio", "tableNumber": "R1", "capacity": 4, "status": "AVAILABLE"},
        {"area": "Rooftop Patio", "tableNumber": "R2", "capacity": 6, "status": "AVAILABLE"},
    ]
    tables_by_number: dict[str, ObjectId] = {}
    for t in tables_spec:
        table = db.diningtables.find_one(
            {"businessId": business_id, "tableNumber": t["tableNumber"]}
        )
        if not table:
            table = {
                "_id": ObjectId(),
                "businessId": business_id,
                "outletId": outlet_id,
                "areaId": areas[t["area"]],
                "tableNumber": t["tableNumber"],
                "capacity": t["capacity"],
                "status": t["status"],
                "activeOrderId": None,
                "createdAt": now,
                "updatedAt": now,
            }
            db.diningtables.insert_one(table)
        tables_by_number[t["tableNumber"]] = table["_id"]

    # Categories
    categories_spec = [
        {"name": "Starters", "sortOrder": 1},
        {"name": "Main Course", "sortOrder": 2},
        {"name": "Breads", "sortOrder": 3},
        {"name": "Beverages", "sortOrder": 4},
    ]
    categories_map: dict[str, ObjectId] = {}
    for c in categories_spec:
        cat = db.categories.find_one({"businessId": business_id, "name": c["name"]})
        if not cat:
            cat = {
                "_id": ObjectId(),
                "businessId": business_id,
                "name": c["name"],
                "sortOrder": c["sortOrder"],
                "isActive": True,
                "createdAt": now,
                "updatedAt": now,
            }
            db.categories.insert_one(cat)
        categories_map[c["name"]] = cat["_id"]

    # Menu Items
    menu_spec = [
        ("Starters", "Paneer Tikka", "Chargrilled cottage cheese with mint chutney", 280, True),
        ("Starters", "Crispy Corn", "Spiced golden sweet corn kernels", 210, True),
        ("Starters", "Chicken 65", "South Indian style spiced crispy chicken", 310, False),
        ("Main Course", "Dal Makhani", "Slow-simmered black lentils with butter & cream", 290, True),
        ("Main Course", "Paneer Butter Masala", "Rich tomato-cashew gravy with paneer cubes", 330, True),
        ("Main Course", "Butter Chicken", "Tandoori chicken in velvety makhani gravy", 380, False),
        ("Main Course", "Veg Dum Biryani", "Fragrant basmati rice cooked with spices & raita", 270, True),
        ("Breads", "Garlic Naan", "Tandoor-baked flatbread with roasted garlic", 75, True),
        ("Breads", "Butter Roti", "Whole wheat tandoori roti brushed with butter", 45, True),
        ("Beverages", "Masala Chai", "Spiced Indian milk tea", 60, True),
        ("Beverages", "Sweet Lassi", "Chilled churned yogurt drink with cardamom", 110, True),
        ("Beverages", "Fresh Lime Soda", "Sweet or salted sparkling nimbu pani", 90, True),
    ]
    menu_by_name: dict[str, dict] = {}
    for cat_name, name, desc, price, is_veg in menu_spec:
        item = db.menuitems.find_one({"businessId": business_id, "name": name})
        if not item:
            item = {
                "_id": ObjectId(),
                "businessId": business_id,
                "categoryId": categories_map[cat_name],
                "name": name,
                "description": desc,
                "price": price,
                "taxRate": tax_rate,
                "isVeg": is_veg,
                "inStock": True,
                "variants": [],
                "createdAt": now,
                "updatedAt": now,
            }
            db.menuitems.insert_one(item)
        menu_by_name[name] = {"id": item["_id"], "price": item["price"]}

    # Ingredients
    ingredients_spec = [
        {"name": "Paneer", "unit": "kg", "currentStock": 2, "minThreshold": 5, "costPerUnit": 360},
        {"name": "Basmati Rice", "unit": "kg", "currentStock": 25, "minThreshold": 10, "costPerUnit": 110},
        {"name": "Chicken Boneless", "unit": "kg", "currentStock": 3, "minThreshold": 5, "costPerUnit": 280},
        {"name": "Amul Butter", "unit": "kg", "currentStock": 8, "minThreshold": 3, "costPerUnit": 520},
        {"name": "Cooking Cream", "unit": "L", "currentStock": 6, "minThreshold": 2, "costPerUnit": 220},
    ]
    for ing in ingredients_spec:
        existing = db.ingredients.find_one({"businessId": business_id, "name": ing["name"]})
        if not existing:
            ing_id = ObjectId()
            db.ingredients.insert_one(
                {
                    "_id": ing_id,
                    "businessId": business_id,
                    **ing,
                    "createdAt": now,
                    "updatedAt": now,
                }
            )
            db.stockmovements.insert_one(
                {
                    "_id": ObjectId(),
                    "businessId": business_id,
                    "ingredientId": ing_id,
                    "type": "PURCHASE",
                    "quantity": ing["currentStock"],
                    "notes": "Initial demo stock",
                    "createdAt": now,
                }
            )

    # Orders
    if db.orders.count_documents({"businessId": business_id}) == 0 and creator_user:
        pt = menu_by_name["Paneer Tikka"]
        bc = menu_by_name["Butter Chicken"]
        gn = menu_by_name["Garlic Naan"]
        dm = menu_by_name["Dal Makhani"]
        sl = menu_by_name["Sweet Lassi"]
        mc = menu_by_name["Masala Chai"]

        sub1 = pt["price"] * 2 + bc["price"] + gn["price"] * 3
        tax1 = round((sub1 * tax_rate) / 100.0, 2)
        total1 = round(sub1 + tax1, 2)
        db.orders.insert_one(
            {
                "_id": ObjectId(),
                "businessId": business_id,
                "outletId": outlet_id,
                "tableId": tables_by_number["T2"],
                "createdById": creator_user["_id"],
                "orderNumber": f"{prefix}-0001",
                "orderType": "DINE_IN",
                "status": "PAID",
                "items": [
                    {"_id": ObjectId(), "menuItemId": pt["id"], "name": "Paneer Tikka", "quantity": 2, "unitPrice": pt["price"], "kotStatus": "SERVED"},
                    {"_id": ObjectId(), "menuItemId": bc["id"], "name": "Butter Chicken", "quantity": 1, "unitPrice": bc["price"], "kotStatus": "SERVED"},
                    {"_id": ObjectId(), "menuItemId": gn["id"], "name": "Garlic Naan", "quantity": 3, "unitPrice": gn["price"], "kotStatus": "SERVED"},
                ],
                "subtotal": sub1,
                "discountAmount": 0,
                "taxAmount": tax1,
                "totalAmount": total1,
                "payments": [{"method": "UPI", "amount": total1, "reference": "UPI-4091283", "paidAt": now}],
                "closedAt": now,
                "createdAt": now,
                "updatedAt": now,
            }
        )

        sub2 = dm["price"] + gn["price"] * 2 + sl["price"]
        tax2 = round((sub2 * tax_rate) / 100.0, 2)
        total2 = round(sub2 + tax2, 2)
        db.orders.insert_one(
            {
                "_id": ObjectId(),
                "businessId": business_id,
                "outletId": outlet_id,
                "tableId": None,
                "createdById": creator_user["_id"],
                "orderNumber": f"{prefix}-0002",
                "orderType": "TAKEAWAY",
                "status": "PAID",
                "items": [
                    {"_id": ObjectId(), "menuItemId": dm["id"], "name": "Dal Makhani", "quantity": 1, "unitPrice": dm["price"], "kotStatus": "SERVED"},
                    {"_id": ObjectId(), "menuItemId": gn["id"], "name": "Garlic Naan", "quantity": 2, "unitPrice": gn["price"], "kotStatus": "SERVED"},
                    {"_id": ObjectId(), "menuItemId": sl["id"], "name": "Sweet Lassi", "quantity": 1, "unitPrice": sl["price"], "kotStatus": "SERVED"},
                ],
                "subtotal": sub2,
                "discountAmount": 0,
                "taxAmount": tax2,
                "totalAmount": total2,
                "payments": [{"method": "CARD", "amount": total2, "reference": "CARD-8821", "paidAt": now}],
                "closedAt": now,
                "createdAt": now,
                "updatedAt": now,
            }
        )

        t1_id = tables_by_number["T1"]
        sub3 = pt["price"] + dm["price"] + gn["price"] * 2 + mc["price"] * 2
        tax3 = round((sub3 * tax_rate) / 100.0, 2)
        total3 = round(sub3 + tax3, 2)
        active_order_id = ObjectId()
        db.orders.insert_one(
            {
                "_id": active_order_id,
                "businessId": business_id,
                "outletId": outlet_id,
                "tableId": t1_id,
                "createdById": creator_user["_id"],
                "orderNumber": f"{prefix}-0003",
                "orderType": "DINE_IN",
                "status": "KOT_SENT",
                "items": [
                    {"_id": ObjectId(), "menuItemId": pt["id"], "name": "Paneer Tikka", "quantity": 1, "unitPrice": pt["price"], "notes": "Extra mint chutney", "kotStatus": "PREPARING"},
                    {"_id": ObjectId(), "menuItemId": dm["id"], "name": "Dal Makhani", "quantity": 1, "unitPrice": dm["price"], "kotStatus": "PENDING"},
                    {"_id": ObjectId(), "menuItemId": gn["id"], "name": "Garlic Naan", "quantity": 2, "unitPrice": gn["price"], "kotStatus": "PENDING"},
                    {"_id": ObjectId(), "menuItemId": mc["id"], "name": "Masala Chai", "quantity": 2, "unitPrice": mc["price"], "notes": "Less sugar", "kotStatus": "READY"},
                ],
                "subtotal": sub3,
                "discountAmount": 0,
                "taxAmount": tax3,
                "totalAmount": total3,
                "payments": [],
                "closedAt": None,
                "createdAt": now,
                "updatedAt": now,
            }
        )
        db.diningtables.update_one(
            {"_id": t1_id},
            {"$set": {"status": "OCCUPIED", "activeOrderId": active_order_id, "updatedAt": now}},
        )


class Command(BaseCommand):
    help = "Seed Spice Garden Kitchen demo business, staff, catalog, inventory, and orders."

    def handle(self, *args, **options):
        db = get_db()
        now = now_utc()

        admin_email = os.getenv("SUPER_ADMIN_EMAIL", "admin@gmail.com").strip().lower()
        admin_password = os.getenv("SUPER_ADMIN_PASSWORD", "123456")
        admin_name = os.getenv("SUPER_ADMIN_NAME", "Foodu Super Admin")

        db.users.find_one_and_update(
            {"email": admin_email},
            {
                "$set": {
                    "name": admin_name,
                    "email": admin_email,
                    "passwordHash": hash_password(admin_password),
                    "role": "SUPER_ADMIN",
                    "isActive": True,
                    "updatedAt": now,
                },
                "$setOnInsert": {"_id": ObjectId(), "createdAt": now},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )

        slug = "spice-garden-kitchen"
        demo_business = db.businesses.find_one({"slug": slug})
        if not demo_business:
            demo_business = {
                "_id": ObjectId(),
                "name": "Spice Garden Kitchen",
                "slug": slug,
                "businessType": "DINE_IN",
                "phone": "+91 80 4123 4567",
                "gstNumber": "29AABCS1429B1ZB",
                "currency": "INR",
                "plan": "GROWTH",
                "status": "ACTIVE",
                "createdAt": now,
                "updatedAt": now,
            }
            db.businesses.insert_one(demo_business)

        demo_outlet = db.outlets.find_one({"businessId": demo_business["_id"]})
        if not demo_outlet:
            demo_outlet = {
                "_id": ObjectId(),
                "businessId": demo_business["_id"],
                "name": "Indiranagar Flagship",
                "address": "100 Feet Road, Indiranagar, Bengaluru, Karnataka 560038",
                "phone": "+91 80 4123 4567",
                "taxRate": 5,
                "invoicePrefix": "SG",
                "isActive": True,
                "createdAt": now,
                "updatedAt": now,
            }
            db.outlets.insert_one(demo_outlet)

        demo_pw_hash = hash_password("Demo@12345")
        users_spec = [
            ("Aarav Sharma", "owner@spicegarden.in", "OWNER"),
            ("Priya Nair", "manager@spicegarden.in", "MANAGER"),
            ("Rohan Verma", "cashier@spicegarden.in", "CASHIER"),
            ("Vikram Patel", "chef@spicegarden.in", "CHEF"),
        ]
        for u_name, u_email, u_role in users_spec:
            if not db.users.find_one({"email": u_email}):
                db.users.insert_one(
                    {
                        "_id": ObjectId(),
                        "businessId": demo_business["_id"],
                        "outletId": demo_outlet["_id"],
                        "name": u_name,
                        "email": u_email,
                        "passwordHash": demo_pw_hash,
                        "role": u_role,
                        "isActive": True,
                        "createdAt": now,
                        "updatedAt": now,
                    }
                )

        for biz in db.businesses.find():
            biz_outlet = db.outlets.find_one({"businessId": biz["_id"]})
            if not biz_outlet:
                continue
            menu_count = db.menuitems.count_documents({"businessId": biz["_id"]})
            table_count = db.diningtables.count_documents({"businessId": biz["_id"]})
            order_count = db.orders.count_documents({"businessId": biz["_id"]})
            if menu_count == 0 and table_count == 0 and order_count == 0:
                creator = db.users.find_one(
                    {"businessId": biz["_id"], "role": "OWNER"}
                ) or db.users.find_one({"businessId": biz["_id"]})
                _seed_tenant_data(db, biz, biz_outlet, creator)
                self.stdout.write(f"Seeded demo data for business: {biz['name']}")

        self.stdout.write(self.style.SUCCESS("Demo seed complete!"))
        self.stdout.write("Owner Login (Spice Garden): owner@spicegarden.in / Demo@12345")
        self.stdout.write(f"Super Admin: {admin_email} / {admin_password}")
