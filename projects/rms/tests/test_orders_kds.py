def test_order_pos_kds_and_settle_lifecycle(api_client):
    reg = api_client.post(
        "/api/auth/register",
        data={
            "businessName": "POS Kitchen",
            "outletName": "Flagship",
            "ownerName": "Chef Owner",
            "email": "pos@kitchen.test",
            "password": "Password123",
        },
        content_type="application/json",
    )
    token = reg.json()["token"]
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    cat = api_client.post(
        "/api/tenant/categories",
        data={"name": "Mains"},
        content_type="application/json",
        **headers,
    ).json()["category"]

    menu_item = api_client.post(
        "/api/tenant/menu-items",
        data={
            "categoryId": cat["id"],
            "name": "Biryani",
            "price": 200,
            "variants": [{"name": "Jumbo", "priceDelta": 100}],
        },
        content_type="application/json",
        **headers,
    ).json()["item"]

    area = api_client.post(
        "/api/tenant/areas",
        data={"name": "Hall"},
        content_type="application/json",
        **headers,
    ).json()["area"]

    table = api_client.post(
        "/api/tenant/tables",
        data={"areaId": area["id"], "tableNumber": "T1", "capacity": 4},
        content_type="application/json",
        **headers,
    ).json()["table"]

    # Place order (tampered unitPrice=1 must be ignored by authoritative server pricing)
    order_res = api_client.post(
        "/api/tenant/orders",
        data={
            "orderType": "DINE_IN",
            "tableId": table["id"],
            "items": [
                {
                    "menuItemId": menu_item["id"],
                    "name": "Biryani",
                    "variantName": "Jumbo",
                    "quantity": 2,
                    "unitPrice": 1,
                }
            ],
        },
        content_type="application/json",
        **headers,
    )
    assert order_res.status_code == 201
    order = order_res.json()["order"]
    assert order["subtotal"] == 600.0
    assert order["taxAmount"] == 30.0
    assert order["totalAmount"] == 630.0
    assert order["orderNumber"] == "INV-0001"
    item_id = order["items"][0]["id"]

    # Table must now be OCCUPIED
    tables = api_client.get("/api/tenant/tables", **headers).json()["tables"]
    assert tables[0]["status"] == "OCCUPIED"
    assert tables[0]["activeOrderId"] == order["id"]

    # KDS shows the ticket
    kds = api_client.get("/api/tenant/kds", **headers).json()["tickets"]
    assert len(kds) == 1
    assert kds[0]["items"][0]["kotStatus"] == "PENDING"

    # Update KDS item to READY
    kot_patch = api_client.patch(
        f"/api/tenant/kds/{order['id']}/items/{item_id}",
        data={"kotStatus": "READY"},
        content_type="application/json",
        **headers,
    )
    assert kot_patch.status_code == 200
    assert kot_patch.json()["kotStatus"] == "READY"

    # Underpayment rejected
    bad_settle = api_client.post(
        f"/api/tenant/orders/{order['id']}/settle",
        data={"payments": [{"method": "CASH", "amount": 500}]},
        content_type="application/json",
        **headers,
    )
    assert bad_settle.status_code == 400

    # Settle full amount
    settle = api_client.post(
        f"/api/tenant/orders/{order['id']}/settle",
        data={"payments": [{"method": "UPI", "amount": 630, "reference": "U1"}]},
        content_type="application/json",
        **headers,
    )
    assert settle.status_code == 200
    assert settle.json()["status"] == "PAID"

    # Table returns to AVAILABLE
    tables_after = api_client.get("/api/tenant/tables", **headers).json()["tables"]
    assert tables_after[0]["status"] == "AVAILABLE"
    assert tables_after[0]["activeOrderId"] is None

    history = api_client.get(
        "/api/tenant/sales-history?status=completed",
        **headers,
    )
    assert history.status_code == 200
    history_data = history.json()
    assert history_data["summary"]["totalTransactions"] == 1
    assert history_data["summary"]["totalSales"] == 630.0
    assert history_data["summary"]["totalTax"] == 30.0
    assert history_data["transactions"][0]["orderNo"] == "INV-0001"
    assert history_data["transactions"][0]["items"] == 2
    assert history_data["transactions"][0]["paymentMethod"] == "UPI"
    assert history_data["transactions"][0]["status"] == "completed"


def test_order_optional_delivery_date_and_time(api_client):
    reg = api_client.post(
        "/api/auth/register",
        data={
            "businessName": "Scheduled Kitchen",
            "outletName": "HQ",
            "ownerName": "Owner",
            "email": "sched@kitchen.test",
            "password": "Password123",
        },
        content_type="application/json",
    )
    token = reg.json()["token"]
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    cat = api_client.post(
        "/api/tenant/categories",
        data={"name": "Mains"},
        content_type="application/json",
        **headers,
    ).json()["category"]

    menu_item = api_client.post(
        "/api/tenant/menu-items",
        data={"categoryId": cat["id"], "name": "Thali", "price": 250},
        content_type="application/json",
        **headers,
    ).json()["item"]

    order_res = api_client.post(
        "/api/tenant/orders",
        data={
            "orderType": "DELIVERY",
            "deliveryDate": "2026-12-30",
            "deliveryTime": "19:30",
            "items": [
                {
                    "menuItemId": menu_item["id"],
                    "name": "Thali",
                    "quantity": 1,
                    "unitPrice": 250,
                }
            ],
        },
        content_type="application/json",
        **headers,
    )
    assert order_res.status_code == 201
    order = order_res.json()["order"]
    assert order["deliveryDate"] == "2026-12-30"
    assert order["deliveryTime"] == "19:30"

    listed = api_client.get("/api/tenant/orders", **headers).json()["orders"]
    assert listed[0]["deliveryDate"] == "2026-12-30"
    assert listed[0]["deliveryTime"] == "19:30"

    bad_date = api_client.post(
        "/api/tenant/orders",
        data={
            "orderType": "DELIVERY",
            "deliveryDate": "30-12-2026",
            "items": [
                {
                    "menuItemId": menu_item["id"],
                    "name": "Thali",
                    "quantity": 1,
                    "unitPrice": 250,
                }
            ],
        },
        content_type="application/json",
        **headers,
    )
    assert bad_date.status_code == 400

    bad_time = api_client.post(
        "/api/tenant/orders",
        data={
            "orderType": "DELIVERY",
            "deliveryTime": "7:30pm",
            "items": [
                {
                    "menuItemId": menu_item["id"],
                    "name": "Thali",
                    "quantity": 1,
                    "unitPrice": 250,
                }
            ],
        },
        content_type="application/json",
        **headers,
    )
    assert bad_time.status_code == 400


def test_clothing_walk_in_order_item_level_gst_and_kds_disabled(api_client):
    reg = api_client.post(
        "/api/auth/register",
        data={
            "businessName": "Style Hub",
            "outletName": "Main Store",
            "businessType": "CLOTHING",
            "ownerName": "Kiran",
            "email": "kiran@stylehub.test",
            "password": "Password123",
        },
        content_type="application/json",
    )
    assert reg.status_code == 201
    headers = {"HTTP_AUTHORIZATION": f"Bearer {reg.json()['token']}"}

    cat = api_client.post(
        "/api/tenant/categories",
        data={"name": "Apparel"},
        content_type="application/json",
        **headers,
    ).json()["category"]

    shirt = api_client.post(
        "/api/tenant/menu-items",
        data={"categoryId": cat["id"], "name": "Cotton Shirt", "price": 500, "taxRate": 5},
        content_type="application/json",
        **headers,
    ).json()["item"]

    jacket = api_client.post(
        "/api/tenant/menu-items",
        data={"categoryId": cat["id"], "name": "Denim Jacket", "price": 1000, "taxRate": 12},
        content_type="application/json",
        **headers,
    ).json()["item"]

    order_res = api_client.post(
        "/api/tenant/orders",
        data={
            "orderType": "WALK_IN",
            "discountAmount": 0,
            "items": [
                {"menuItemId": shirt["id"], "name": "Cotton Shirt", "quantity": 1, "unitPrice": 500},
                {"menuItemId": jacket["id"], "name": "Denim Jacket", "quantity": 1, "unitPrice": 1000},
            ],
        },
        content_type="application/json",
        **headers,
    )
    assert order_res.status_code == 201
    order = order_res.json()["order"]
    assert order["orderType"] == "WALK_IN"
    assert order["status"] == "OPEN"
    assert order["subtotal"] == 1500.0
    assert order["taxAmount"] == 145.0  # 5% of 500 (25) + 12% of 1000 (120)
    assert order["totalAmount"] == 1645.0
    assert {i["taxRate"] for i in order["items"]} == {5.0, 12.0}
    assert {i["kotStatus"] for i in order["items"]} == {"NONE"}

    # Prorated discount (10% off 1500 = 150) -> tax should be 145 * 0.9 = 130.5
    disc_res = api_client.post(
        "/api/tenant/orders",
        data={
            "orderType": "WALK_IN",
            "discountAmount": 150,
            "items": [
                {"menuItemId": shirt["id"], "name": "Cotton Shirt", "quantity": 1, "unitPrice": 500},
                {"menuItemId": jacket["id"], "name": "Denim Jacket", "quantity": 1, "unitPrice": 1000},
            ],
        },
        content_type="application/json",
        **headers,
    )
    assert disc_res.status_code == 201
    disc_order = disc_res.json()["order"]
    assert disc_order["taxAmount"] == 130.5
    assert disc_order["totalAmount"] == 1480.5

    # KDS is disabled for CLOTHING
    kds = api_client.get("/api/tenant/kds", **headers).json()["tickets"]
    assert kds == []

    # Passing tableId is rejected when tables module is disabled
    bad_table = api_client.post(
        "/api/tenant/orders",
        data={
            "orderType": "WALK_IN",
            "tableId": "507f1f77bcf86cd799439011",
            "items": [
                {"menuItemId": shirt["id"], "name": "Cotton Shirt", "quantity": 1, "unitPrice": 500},
            ],
        },
        content_type="application/json",
        **headers,
    )
    assert bad_table.status_code == 400


def test_clothing_variant_stock_deduction_and_barcode_lookup(api_client, clean_test_db):
    reg = api_client.post(
        "/api/auth/register",
        data={
            "businessName": "ThreadCraft",
            "outletName": "Flagship",
            "businessType": "CLOTHING",
            "ownerName": "Riya",
            "email": "riya@threadcraft.test",
            "password": "Password123",
        },
        content_type="application/json",
    )
    assert reg.status_code == 201
    headers = {"HTTP_AUTHORIZATION": f"Bearer {reg.json()['token']}"}

    cat = api_client.post(
        "/api/tenant/categories",
        data={"name": "Shirts"},
        content_type="application/json",
        **headers,
    ).json()["category"]

    item_res = api_client.post(
        "/api/tenant/menu-items",
        data={
            "categoryId": cat["id"],
            "name": "Oxford Shirt",
            "brand": "ThreadCraft",
            "sku": "OX-SHIRT",
            "barcode": "8901000000001",
            "hsnCode": "6205",
            "mrp": 1499,
            "costPrice": 600,
            "price": 1200,
            "taxRate": 12,
            "trackInventory": True,
            "variants": [
                {
                    "name": "M / Black",
                    "size": "M",
                    "color": "Black",
                    "sku": "OX-M-BLK",
                    "barcode": "8901000000011",
                    "priceDelta": 0,
                    "stockQty": 2,
                },
                {
                    "name": "L / White",
                    "size": "L",
                    "color": "White",
                    "sku": "OX-L-WHT",
                    "barcode": "8901000000012",
                    "priceDelta": 100,
                    "stockQty": 1,
                },
            ],
        },
        content_type="application/json",
        **headers,
    )
    assert item_res.status_code == 201
    item = item_res.json()["item"]
    assert item["brand"] == "ThreadCraft"
    assert item["hsnCode"] == "6205"
    assert item["totalStock"] == 3.0

    # Barcode lookup matches variant barcode
    lookup = api_client.get(
        "/api/tenant/menu-items?barcode=8901000000011",
        **headers,
    )
    assert lookup.status_code == 200
    assert len(lookup.json()["items"]) == 1
    assert lookup.json()["items"][0]["id"] == item["id"]

    # Order 2x M / Black -> deducts variant stock to 0 and records SALE movement
    sale1 = api_client.post(
        "/api/tenant/orders",
        data={
            "orderType": "WALK_IN",
            "items": [
                {
                    "menuItemId": item["id"],
                    "name": "Oxford Shirt",
                    "variantName": "M / Black",
                    "quantity": 2,
                    "unitPrice": 1200,
                }
            ],
        },
        content_type="application/json",
        **headers,
    )
    assert sale1.status_code == 201
    assert sale1.json()["order"]["items"][0]["sku"] == "OX-M-BLK"
    assert sale1.json()["order"]["items"][0]["barcode"] == "8901000000011"

    refreshed = api_client.get("/api/tenant/menu-items", **headers).json()["items"][0]
    by_name = {v["name"]: v for v in refreshed["variants"]}
    assert by_name["M / Black"]["stockQty"] == 0.0
    assert by_name["L / White"]["stockQty"] == 1.0
    assert refreshed["totalStock"] == 1.0
    assert refreshed["inStock"] is True

    movements = list(clean_test_db.stockmovements.find({"type": "SALE"}))
    assert len(movements) == 1
    assert movements[0]["quantity"] == -2.0
    assert movements[0]["variantName"] == "M / Black"

    # Selling out-of-stock variant rejected
    oversell = api_client.post(
        "/api/tenant/orders",
        data={
            "orderType": "WALK_IN",
            "items": [
                {
                    "menuItemId": item["id"],
                    "name": "Oxford Shirt",
                    "variantName": "M / Black",
                    "quantity": 1,
                    "unitPrice": 1200,
                }
            ],
        },
        content_type="application/json",
        **headers,
    )
    assert oversell.status_code == 400
    assert "insufficient stock" in oversell.json()["error"].lower()

    # Selling last remaining variant flips product inStock to False
    sale2 = api_client.post(
        "/api/tenant/orders",
        data={
            "orderType": "WALK_IN",
            "items": [
                {
                    "menuItemId": item["id"],
                    "name": "Oxford Shirt",
                    "variantName": "L / White",
                    "quantity": 1,
                    "unitPrice": 1300,
                }
            ],
        },
        content_type="application/json",
        **headers,
    )
    assert sale2.status_code == 201
    after_sellout = api_client.get("/api/tenant/menu-items", **headers).json()["items"][0]
    assert after_sellout["totalStock"] == 0.0
    assert after_sellout["inStock"] is False


def test_edit_and_delete_order_updates_stock_tables_customers_and_totals(
    api_client, clean_test_db
):
    reg = api_client.post(
        "/api/auth/register",
        data={
            "businessName": "Bill Edit Test",
            "outletName": "Main",
            "businessType": "DINE_IN",
            "ownerName": "Owner",
            "email": "edit@bill.test",
            "password": "Password123",
        },
        content_type="application/json",
    )
    assert reg.status_code == 201
    owner_headers = {"HTTP_AUTHORIZATION": f"Bearer {reg.json()['token']}"}

    # Create cashier user to verify RBAC
    cashier_res = api_client.post(
        "/api/tenant/staff",
        data={
            "name": "Cashier User",
            "email": "cashier@bill.test",
            "password": "Password123",
            "role": "CASHIER",
        },
        content_type="application/json",
        **owner_headers,
    )
    assert cashier_res.status_code == 201
    cashier_login = api_client.post(
        "/api/auth/login",
        data={"email": "cashier@bill.test", "password": "Password123"},
        content_type="application/json",
    )
    cashier_headers = {"HTTP_AUTHORIZATION": f"Bearer {cashier_login.json()['token']}"}

    cat = api_client.post(
        "/api/tenant/categories",
        data={"name": "Mains"},
        content_type="application/json",
        **owner_headers,
    ).json()["category"]

    dish = api_client.post(
        "/api/tenant/menu-items",
        data={
            "categoryId": cat["id"],
            "name": "Special Thali",
            "price": 200,
            "taxRate": 5,
            "trackInventory": True,
            "stockQty": 2,
        },
        content_type="application/json",
        **owner_headers,
    ).json()["item"]

    area = api_client.post(
        "/api/tenant/areas",
        data={"name": "Hall"},
        content_type="application/json",
        **owner_headers,
    ).json()["area"]

    t1 = api_client.post(
        "/api/tenant/tables",
        data={"areaId": area["id"], "tableNumber": "T1", "capacity": 4},
        content_type="application/json",
        **owner_headers,
    ).json()["table"]
    t2 = api_client.post(
        "/api/tenant/tables",
        data={"areaId": area["id"], "tableNumber": "T2", "capacity": 4},
        content_type="application/json",
        **owner_headers,
    ).json()["table"]

    cust1 = api_client.post(
        "/api/tenant/customers",
        data={"name": "Amit", "phone": "9000000001"},
        content_type="application/json",
        **owner_headers,
    ).json()["customer"]
    cust2 = api_client.post(
        "/api/tenant/customers",
        data={"name": "Priya", "phone": "9000000002"},
        content_type="application/json",
        **owner_headers,
    ).json()["customer"]

    # Create order using all 2 units of stock (flips inStock -> False)
    created = api_client.post(
        "/api/tenant/orders",
        data={
            "orderType": "DINE_IN",
            "tableId": t1["id"],
            "customerId": cust1["id"],
            "items": [
                {
                    "menuItemId": dish["id"],
                    "name": "Special Thali",
                    "quantity": 2,
                    "unitPrice": 200,
                }
            ],
        },
        content_type="application/json",
        **owner_headers,
    )
    assert created.status_code == 201
    order = created.json()["order"]
    assert order["totalAmount"] == 420.0

    # Cashier cannot edit or delete
    assert (
        api_client.patch(
            f"/api/tenant/orders/{order['id']}",
            data={"discountAmount": 10},
            content_type="application/json",
            **cashier_headers,
        ).status_code
        == 403
    )
    assert (
        api_client.delete(
            f"/api/tenant/orders/{order['id']}",
            **cashier_headers,
        ).status_code
        == 403
    )

    # Owner edits order: move table T1->T2, qty 2->1 (should work even though item is out of stock), add discount
    edited = api_client.patch(
        f"/api/tenant/orders/{order['id']}",
        data={
            "tableId": t2["id"],
            "discountAmount": 50,
            "deliveryDate": "2026-12-31",
            "deliveryTime": "18:00",
            "items": [
                {
                    "menuItemId": dish["id"],
                    "name": "Special Thali",
                    "quantity": 1,
                    "unitPrice": 1,  # ignored; server uses DB price 200
                    "notes": "Less spicy",
                }
            ],
        },
        content_type="application/json",
        **owner_headers,
    )
    assert edited.status_code == 200
    e_order = edited.json()["order"]
    assert e_order["tableId"] == t2["id"]
    assert e_order["subtotal"] == 200.0
    assert e_order["discountAmount"] == 50.0
    assert e_order["taxAmount"] == 7.5
    assert e_order["totalAmount"] == 157.5
    assert e_order["deliveryDate"] == "2026-12-31"
    assert e_order["deliveryTime"] == "18:00"
    assert e_order["items"][0]["notes"] == "Less spicy"

    # Table T1 freed, T2 occupied
    tables = {
        t["tableNumber"]: t
        for t in api_client.get("/api/tenant/tables", **owner_headers).json()["tables"]
    }
    assert tables["T1"]["status"] == "AVAILABLE"
    assert tables["T2"]["status"] == "OCCUPIED"
    assert tables["T2"]["activeOrderId"] == order["id"]

    # Stock restored from 0 -> 1 and inStock flipped back to True
    dish_after_edit = api_client.get("/api/tenant/menu-items", **owner_headers).json()["items"][0]
    assert dish_after_edit["stockQty"] == 1.0
    assert dish_after_edit["inStock"] is True

    # Settle order, then edit customer & payment method on PAID bill
    settle = api_client.post(
        f"/api/tenant/orders/{order['id']}/settle",
        data={"payments": [{"method": "CASH", "amount": 157.5}]},
        content_type="application/json",
        **owner_headers,
    )
    assert settle.status_code == 200

    paid_edit = api_client.patch(
        f"/api/tenant/orders/{order['id']}",
        data={"customerId": cust2["id"], "paymentMethod": "UPI"},
        content_type="application/json",
        **owner_headers,
    )
    assert paid_edit.status_code == 200
    assert paid_edit.json()["order"]["customerId"] == cust2["id"]
    assert paid_edit.json()["order"]["payments"][0]["method"] == "UPI"

    customers = {
        c["name"]: c
        for c in api_client.get("/api/tenant/customers", **owner_headers).json()["customers"]
    }
    assert customers["Amit"]["totalVisits"] == 0
    assert customers["Amit"]["totalSpent"] == 0.0
    assert customers["Priya"]["totalVisits"] == 1
    assert customers["Priya"]["totalSpent"] == 157.5

    # Delete PAID bill -> restores remaining stock (1->2), decrements Priya stats to 0, removes SALE movements
    deleted = api_client.delete(
        f"/api/tenant/orders/{order['id']}",
        **owner_headers,
    )
    assert deleted.status_code == 200
    assert deleted.json()["ok"] is True

    assert (
        api_client.get(f"/api/tenant/orders/{order['id']}", **owner_headers).status_code == 404
    )
    dish_after_del = api_client.get("/api/tenant/menu-items", **owner_headers).json()["items"][0]
    assert dish_after_del["stockQty"] == 2.0
    assert dish_after_del["inStock"] is True
    assert clean_test_db.stockmovements.count_documents({"type": "SALE"}) == 0

    customers_after = {
        c["name"]: c
        for c in api_client.get("/api/tenant/customers", **owner_headers).json()["customers"]
    }
    assert customers_after["Priya"]["totalVisits"] == 0
    assert customers_after["Priya"]["totalSpent"] == 0.0
