from bson import ObjectId
from projects.rms.core.utils import hash_password, now_utc


def _create_super_admin_and_login(api_client, db):
    now = now_utc()
    db.users.insert_one(
        {
            "_id": ObjectId(),
            "name": "Super Admin",
            "email": "super@foodu.test",
            "passwordHash": hash_password("Admin123"),
            "role": "SUPER_ADMIN",
            "isActive": True,
            "createdAt": now,
            "updatedAt": now,
        }
    )
    res = api_client.post(
        "/api/auth/login",
        data={"email": "super@foodu.test", "password": "Admin123"},
        content_type="application/json",
    )
    assert res.status_code == 200
    return res.json()["token"]


def test_admin_rbac_and_business_management(api_client, clean_test_db):
    # Register a tenant owner
    owner_res = api_client.post(
        "/api/auth/register",
        data={
            "businessName": "Curry House",
            "outletName": "Downtown",
            "ownerName": "Ravi",
            "email": "ravi@curry.test",
            "password": "Password123",
        },
        content_type="application/json",
    )
    owner_token = owner_res.json()["token"]
    biz_id = owner_res.json()["business"]["id"]

    # Non-super-admin blocked from /api/admin/*
    denied = api_client.get(
        "/api/admin/stats", HTTP_AUTHORIZATION=f"Bearer {owner_token}"
    )
    assert denied.status_code == 403

    admin_token = _create_super_admin_and_login(api_client, clean_test_db)

    stats = api_client.get(
        "/api/admin/stats", HTTP_AUTHORIZATION=f"Bearer {admin_token}"
    )
    assert stats.status_code == 200
    assert stats.json()["totalBusinesses"] == 1
    assert stats.json()["activeBusinesses"] == 1

    biz_list = api_client.get(
        "/api/admin/businesses?search=curry",
        HTTP_AUTHORIZATION=f"Bearer {admin_token}",
    )
    assert biz_list.status_code == 200
    assert biz_list.json()["total"] == 1
    assert biz_list.json()["businesses"][0]["outletCount"] == 1
    assert biz_list.json()["businesses"][0]["userCount"] == 1

    plan_res = api_client.patch(
        f"/api/admin/businesses/{biz_id}/plan",
        data={"plan": "ENTERPRISE"},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {admin_token}",
    )
    assert plan_res.status_code == 200
    assert plan_res.json()["business"]["plan"] == "ENTERPRISE"

    status_res = api_client.patch(
        f"/api/admin/businesses/{biz_id}/status",
        data={"status": "SUSPENDED"},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {admin_token}",
    )
    assert status_res.status_code == 200
    assert status_res.json()["business"]["status"] == "SUSPENDED"
