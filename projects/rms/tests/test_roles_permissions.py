def test_custom_roles_crud_permissions_and_enforcement(api_client):
    reg = api_client.post(
        "/api/auth/register",
        data={
            "businessName": "RBAC Kitchen",
            "outletName": "HQ",
            "businessType": "DINE_IN",
            "ownerName": "Owner",
            "email": "owner@rbac.test",
            "password": "Password123",
        },
        content_type="application/json",
    )
    assert reg.status_code == 201
    owner_headers = {"HTTP_AUTHORIZATION": f"Bearer {reg.json()['token']}"}

    # Owner gets default system roles
    roles_res = api_client.get("/api/tenant/roles", **owner_headers)
    assert roles_res.status_code == 200
    roles_by_key = {r["key"]: r for r in roles_res.json()["roles"]}
    assert set(roles_by_key.keys()) == {"OWNER", "MANAGER", "CASHIER", "CHEF", "WAITER"}
    assert roles_by_key["OWNER"]["isProtected"] is True

    # Owner role cannot be modified or deleted
    assert (
        api_client.patch(
            "/api/tenant/roles/OWNER",
            data={"name": "Hacked"},
            content_type="application/json",
            **owner_headers,
        ).status_code
        == 403
    )
    assert api_client.delete("/api/tenant/roles/OWNER", **owner_headers).status_code == 403

    # Create a custom role with read/create/update on orders (no delete), read on reports
    create_role = api_client.post(
        "/api/tenant/roles",
        data={
            "name": "Billing Supervisor",
            "description": "Can edit bills and view reports",
            "permissions": {
                "orders": {"create": True, "read": True, "update": True, "delete": False},
                "reports": {"create": False, "read": True, "update": False, "delete": False},
                "pos": {"create": True, "read": False, "update": False, "delete": False},
            },
        },
        content_type="application/json",
        **owner_headers,
    )
    assert create_role.status_code == 201
    role = create_role.json()["role"]
    assert role["key"] == "BILLING_SUPERVISOR"
    # Auto-normalized: pos.create=True implies pos.read=True
    assert role["permissions"]["pos"]["read"] is True

    # Duplicate key rejected
    dup_role = api_client.post(
        "/api/tenant/roles",
        data={
            "name": "Billing Supervisor",
            "key": "BILLING_SUPERVISOR",
            "permissions": {},
        },
        content_type="application/json",
        **owner_headers,
    )
    assert dup_role.status_code == 409

    # Create staff member with custom role
    staff_res = api_client.post(
        "/api/tenant/staff",
        data={
            "name": "Sam Sup",
            "email": "sam@rbac.test",
            "password": "Password123",
            "role": "BILLING_SUPERVISOR",
        },
        content_type="application/json",
        **owner_headers,
    )
    assert staff_res.status_code == 201
    staff_id = staff_res.json()["staff"]["id"]
    assert staff_res.json()["staff"]["roleName"] == "Billing Supervisor"

    # Log in as custom role user and verify /auth/me includes permissions
    sam_login = api_client.post(
        "/api/auth/login",
        data={"email": "sam@rbac.test", "password": "Password123"},
        content_type="application/json",
    )
    assert sam_login.status_code == 200
    sam_headers = {"HTTP_AUTHORIZATION": f"Bearer {sam_login.json()['token']}"}

    me = api_client.get("/api/auth/me", **sam_headers).json()
    assert me["user"]["role"] == "BILLING_SUPERVISOR"
    assert me["user"]["roleName"] == "Billing Supervisor"
    assert me["permissions"]["orders"]["update"] is True
    assert me["permissions"]["orders"]["delete"] is False

    # Seed category, item, order as owner
    cat = api_client.post(
        "/api/tenant/categories",
        data={"name": "Mains"},
        content_type="application/json",
        **owner_headers,
    ).json()["category"]
    item = api_client.post(
        "/api/tenant/menu-items",
        data={"categoryId": cat["id"], "name": "Dosa", "price": 100},
        content_type="application/json",
        **owner_headers,
    ).json()["item"]
    order = api_client.post(
        "/api/tenant/orders",
        data={
            "orderType": "TAKEAWAY",
            "items": [
                {"menuItemId": item["id"], "name": "Dosa", "quantity": 1, "unitPrice": 100}
            ],
        },
        content_type="application/json",
        **sam_headers,
    ).json()["order"]

    # Sam CAN read reports, edit orders, and read menu (via pos.read)
    assert api_client.get("/api/tenant/reports/summary", **sam_headers).status_code == 200
    assert api_client.get("/api/tenant/menu-items", **sam_headers).status_code == 200
    assert (
        api_client.patch(
            f"/api/tenant/orders/{order['id']}",
            data={"discountAmount": 10},
            content_type="application/json",
            **sam_headers,
        ).status_code
        == 200
    )

    # Sam CANNOT delete orders, create menu items, read staff, or update settings
    assert (
        api_client.delete(f"/api/tenant/orders/{order['id']}", **sam_headers).status_code
        == 403
    )
    assert (
        api_client.post(
            "/api/tenant/menu-items",
            data={"categoryId": cat["id"], "name": "Idli", "price": 50},
            content_type="application/json",
            **sam_headers,
        ).status_code
        == 403
    )
    assert api_client.get("/api/tenant/staff", **sam_headers).status_code == 403
    assert (
        api_client.patch(
            "/api/tenant/settings",
            data={"businessName": "Nope"},
            content_type="application/json",
            **sam_headers,
        ).status_code
        == 403
    )

    # Owner updates role to grant orders.delete -> takes effect immediately
    grant = api_client.patch(
        "/api/tenant/roles/BILLING_SUPERVISOR",
        data={
            "permissions": {
                "orders": {"create": True, "read": True, "update": True, "delete": True},
                "reports": {"create": False, "read": True, "update": False, "delete": False},
            }
        },
        content_type="application/json",
        **owner_headers,
    )
    assert grant.status_code == 200
    assert (
        api_client.delete(f"/api/tenant/orders/{order['id']}", **sam_headers).status_code
        == 200
    )

    # Cannot delete role while Sam is assigned
    assert (
        api_client.delete("/api/tenant/roles/BILLING_SUPERVISOR", **owner_headers).status_code
        == 409
    )

    # Reassign Sam to CASHIER -> custom role can now be deleted
    reassign = api_client.patch(
        f"/api/tenant/staff/{staff_id}",
        data={"role": "CASHIER"},
        content_type="application/json",
        **owner_headers,
    )
    assert reassign.status_code == 200
    assert reassign.json()["role"] == "CASHIER"

    assert (
        api_client.delete("/api/tenant/roles/BILLING_SUPERVISOR", **owner_headers).status_code
        == 200
    )

    # Built-in role can be customized and reset back to default
    customize_cashier = api_client.patch(
        "/api/tenant/roles/CASHIER",
        data={
            "permissions": {
                "orders": {"create": True, "read": True, "update": True, "delete": False}
            }
        },
        content_type="application/json",
        **owner_headers,
    )
    assert customize_cashier.status_code == 200
    assert customize_cashier.json()["role"]["isCustomized"] is True

    me_custom = api_client.get("/api/auth/me", **sam_headers).json()
    assert me_custom["permissions"]["orders"]["update"] is True

    reset_cashier = api_client.delete("/api/tenant/roles/CASHIER", **owner_headers)
    assert reset_cashier.status_code == 200
    assert reset_cashier.json()["reset"] is True

    me_reset = api_client.get("/api/auth/me", **sam_headers).json()
    assert me_reset["permissions"]["orders"]["update"] is False
