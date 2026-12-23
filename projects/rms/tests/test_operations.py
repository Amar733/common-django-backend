def test_inventory_staff_reports_and_customers(api_client):
    reg = api_client.post(
        "/api/auth/register",
        data={
            "businessName": "Ops Kitchen",
            "outletName": "Main",
            "ownerName": "Owner",
            "email": "ops@kitchen.test",
            "password": "Password123",
        },
        content_type="application/json",
    )
    owner_token = reg.json()["token"]
    owner_headers = {"HTTP_AUTHORIZATION": f"Bearer {owner_token}"}

    # Inventory create + adjust + clamp >= 0
    ing = api_client.post(
        "/api/tenant/inventory",
        data={"name": "Paneer", "unit": "kg", "currentStock": 4, "minThreshold": 5},
        content_type="application/json",
        **owner_headers,
    ).json()["ingredient"]
    assert ing["isLow"] is True

    adj = api_client.post(
        f"/api/tenant/inventory/{ing['id']}/adjust",
        data={"type": "WASTAGE", "quantity": 10, "notes": "Spoiled"},
        content_type="application/json",
        **owner_headers,
    )
    assert adj.status_code == 200
    assert adj.json()["currentStock"] == 0.0

    # Staff create & RBAC check
    staff_res = api_client.post(
        "/api/tenant/staff",
        data={
            "name": "Chef Guy",
            "email": "chef@kitchen.test",
            "password": "Password123",
            "role": "CHEF",
        },
        content_type="application/json",
        **owner_headers,
    )
    assert staff_res.status_code == 201

    chef_login = api_client.post(
        "/api/auth/login",
        data={"email": "chef@kitchen.test", "password": "Password123"},
        content_type="application/json",
    )
    chef_token = chef_login.json()["token"]
    denied_staff = api_client.get(
        "/api/tenant/staff", HTTP_AUTHORIZATION=f"Bearer {chef_token}"
    )
    assert denied_staff.status_code == 403

    # Customers CRUD + duplicate phone 409
    cust_res = api_client.post(
        "/api/tenant/customers",
        data={"name": "John Doe", "phone": "9998887776", "email": "john@x.test"},
        content_type="application/json",
        **owner_headers,
    )
    assert cust_res.status_code == 201

    dup_cust = api_client.post(
        "/api/tenant/customers",
        data={"name": "Jane Doe", "phone": "9998887776"},
        content_type="application/json",
        **owner_headers,
    )
    assert dup_cust.status_code == 409

    search_cust = api_client.get(
        "/api/tenant/customers?search=john", **owner_headers
    )
    assert len(search_cust.json()["customers"]) == 1

    # Reports summary (empty -> zeros)
    report = api_client.get("/api/tenant/reports/summary", **owner_headers)
    assert report.status_code == 200
    assert report.json()["orderCount"] == 0
    assert report.json()["totalRevenue"] == 0
