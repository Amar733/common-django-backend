from projects.rms.core.utils import hash_password, now_utc


def test_health(api_client):
    res = api_client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["service"] == "foodu-rms-django"


def test_register_login_me_logout_flow(api_client):
    reg_res = api_client.post(
        "/api/auth/register",
        data={
            "businessName": "Test Bistro",
            "outletName": "Main Branch",
            "businessType": "DINE_IN",
            "ownerName": "Alice Owner",
            "email": "alice@bistro.test",
            "phone": "9876543210",
            "password": "Password123",
        },
        content_type="application/json",
    )
    assert reg_res.status_code == 201
    reg_data = reg_res.json()
    assert reg_data["user"]["role"] == "OWNER"
    assert reg_data["business"]["slug"] == "test-bistro"
    assert "foodu_session" in reg_res.cookies

    # Duplicate email rejected
    dup_res = api_client.post(
        "/api/auth/register",
        data={
            "businessName": "Another Bistro",
            "outletName": "Main",
            "ownerName": "Bob",
            "email": "alice@bistro.test",
            "password": "Password123",
        },
        content_type="application/json",
    )
    assert dup_res.status_code == 409
    assert "error" in dup_res.json()

    # /me works via cookie automatically stored on Django test Client
    me_res = api_client.get("/api/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["user"]["email"] == "alice@bistro.test"

    # Logout clears cookie
    logout_res = api_client.post("/api/auth/logout")
    assert logout_res.status_code == 200
    assert logout_res.json()["ok"] is True

    me_after = api_client.get("/api/auth/me")
    assert me_after.status_code == 401
    assert me_after.json()["error"] == "Authentication required"

    # Login via Bearer token also works
    login_res = api_client.post(
        "/api/auth/login",
        data={"email": "alice@bistro.test", "password": "Password123"},
        content_type="application/json",
    )
    assert login_res.status_code == 200
    token = login_res.json()["token"]
    bearer_me = api_client.get("/api/auth/me", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert bearer_me.status_code == 200


def test_suspended_business_blocked_on_login_and_tenant_routes(api_client, clean_test_db):
    reg_res = api_client.post(
        "/api/auth/register",
        data={
            "businessName": "Suspended Cafe",
            "outletName": "HQ",
            "ownerName": "Sam",
            "email": "sam@cafe.test",
            "password": "Password123",
        },
        content_type="application/json",
    )
    assert reg_res.status_code == 201
    biz_id = reg_res.json()["business"]["id"]

    from bson import ObjectId

    clean_test_db.businesses.update_one(
        {"_id": ObjectId(biz_id)}, {"$set": {"status": "SUSPENDED", "updatedAt": now_utc()}}
    )

    tenant_res = api_client.get("/api/tenant/overview")
    assert tenant_res.status_code == 403
    assert "suspended" in tenant_res.json()["error"].lower()

    login_res = api_client.post(
        "/api/auth/login",
        data={"email": "sam@cafe.test", "password": "Password123"},
        content_type="application/json",
    )
    assert login_res.status_code == 403
    assert "suspended" in login_res.json()["error"].lower()


def test_validation_error_uses_error_key(api_client):
    res = api_client.post(
        "/api/auth/login",
        data={"email": "not-an-email", "password": ""},
        content_type="application/json",
    )
    assert res.status_code == 400
    assert "error" in res.json()


def test_clothing_business_type_and_modules(api_client):
    reg = api_client.post(
        "/api/auth/register",
        data={
            "businessName": "Urban Loom Apparel",
            "outletName": "MG Road Store",
            "businessType": "CLOTHING",
            "ownerName": "Maya Retail",
            "email": "maya@urbanloom.test",
            "password": "Password123",
        },
        content_type="application/json",
    )
    assert reg.status_code == 201
    biz = reg.json()["business"]
    assert biz["businessType"] == "CLOTHING"
    assert biz["modules"]["tables"] is False
    assert biz["modules"]["kds"] is False
    assert biz["modules"]["vegTag"] is False
    assert biz["modules"]["skuBarcode"] is True
    assert biz["modules"]["returns"] is True
    assert biz["modules"]["variantsMode"] == "SIZE_COLOR"

    me = api_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["business"]["modules"]["variantsMode"] == "SIZE_COLOR"
