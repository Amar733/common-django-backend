def _register_tenant(api_client, name: str, email: str) -> str:
    res = api_client.post(
        "/api/auth/register",
        data={
            "businessName": name,
            "outletName": "Main",
            "ownerName": "Owner",
            "email": email,
            "password": "Password123",
        },
        content_type="application/json",
    )
    assert res.status_code == 201
    return res.json()["token"]


def test_tenant_isolation_and_catalog_floor_settings(api_client):
    token_a = _register_tenant(api_client, "Tenant A", "a@tenant.test")
    token_b = _register_tenant(api_client, "Tenant B", "b@tenant.test")

    # Tenant A creates category & menu item
    cat_res = api_client.post(
        "/api/tenant/categories",
        data={"name": "Starters", "sortOrder": 1},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {token_a}",
    )
    assert cat_res.status_code == 201
    cat_id = cat_res.json()["category"]["id"]

    # Tenant B cannot see or delete Tenant A's category
    b_cats = api_client.get(
        "/api/tenant/categories", HTTP_AUTHORIZATION=f"Bearer {token_b}"
    )
    assert b_cats.status_code == 200
    assert b_cats.json()["categories"] == []

    b_del = api_client.delete(
        f"/api/tenant/categories/{cat_id}", HTTP_AUTHORIZATION=f"Bearer {token_b}"
    )
    assert b_del.status_code == 404

    item_res = api_client.post(
        "/api/tenant/menu-items",
        data={
            "categoryId": cat_id,
            "name": "Paneer Tikka",
            "price": 250,
            "variants": [{"name": "Large", "priceDelta": 80}],
        },
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {token_a}",
    )
    assert item_res.status_code == 201
    item_id = item_res.json()["item"]["id"]

    stock_res = api_client.patch(
        f"/api/tenant/menu-items/{item_id}/stock",
        data={"inStock": False},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {token_a}",
    )
    assert stock_res.status_code == 200
    assert stock_res.json()["inStock"] is False

    # Area + Table + Cascade delete
    area_res = api_client.post(
        "/api/tenant/areas",
        data={"name": "Patio"},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {token_a}",
    )
    assert area_res.status_code == 201
    area_id = area_res.json()["area"]["id"]

    table_res = api_client.post(
        "/api/tenant/tables",
        data={"areaId": area_id, "tableNumber": "P1", "capacity": 4},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {token_a}",
    )
    assert table_res.status_code == 201

    del_area = api_client.delete(
        f"/api/tenant/areas/{area_id}", HTTP_AUTHORIZATION=f"Bearer {token_a}"
    )
    assert del_area.status_code == 200

    tables_after = api_client.get(
        "/api/tenant/tables", HTTP_AUTHORIZATION=f"Bearer {token_a}"
    )
    assert tables_after.json()["tables"] == []

    # Settings
    patch_settings = api_client.patch(
        "/api/tenant/settings",
        data={"taxRate": 12, "invoicePrefix": "TA"},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {token_a}",
    )
    assert patch_settings.status_code == 200
    assert patch_settings.json()["outlet"]["taxRate"] == 12
    assert patch_settings.json()["outlet"]["invoicePrefix"] == "TA"


def test_tenant_reservation_date_filter(api_client, clean_test_db):
    token_a = _register_tenant(api_client, "Reservation Tenant", "reservations@tenant.test")
    token_b = _register_tenant(api_client, "Other Tenant", "other-reservations@tenant.test")

    business_a = clean_test_db.businesses.find_one({"name": "Reservation Tenant"})
    business_b = clean_test_db.businesses.find_one({"name": "Other Tenant"})
    outlet_a = clean_test_db.outlets.find_one({"businessId": business_a["_id"]})
    outlet_b = clean_test_db.outlets.find_one({"businessId": business_b["_id"]})

    clean_test_db.reservations.insert_many(
        [
            {
                "businessId": business_a["_id"],
                "outletId": outlet_a["_id"],
                "date": "2026-12-23",
                "reservationTime": "19:30",
                "customerName": "A Guest",
                "partySize": 4,
                "status": "CONFIRMED",
            },
            {
                "businessId": business_a["_id"],
                "outletId": outlet_a["_id"],
                "date": "2026-12-24",
                "reservationTime": "20:00",
                "customerName": "Tomorrow Guest",
                "partySize": 2,
                "status": "PENDING",
            },
            {
                "businessId": business_b["_id"],
                "outletId": outlet_b["_id"],
                "date": "2026-12-23",
                "reservationTime": "21:00",
                "customerName": "Other Guest",
                "partySize": 6,
                "status": "CONFIRMED",
            },
        ]
    )

    res = api_client.get(
        "/api/tenant/reservations?date=2026-12-23",
        HTTP_AUTHORIZATION=f"Bearer {token_a}",
    )
    assert res.status_code == 200
    reservations = res.json()["reservations"]
    assert [item["customerName"] for item in reservations] == ["A Guest"]

    invalid = api_client.get(
        "/api/tenant/reservations?date=23-12-2026",
        HTTP_AUTHORIZATION=f"Bearer {token_a}",
    )
    assert invalid.status_code == 400
