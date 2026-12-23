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
