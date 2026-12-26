from bson import ObjectId
from django.http import JsonResponse
from ninja import Router
from ninja.errors import HttpError

from projects.rms.schemas.auth import LoginIn, RegisterIn
from projects.rms.core.auth import (
    AuthUser,
    JWTAuth,
    clear_session_cookie,
    set_session_cookie,
    sign_jwt,
)
from projects.rms.core.db import get_db
from projects.rms.core.modules import get_default_modules, resolve_business_modules
from projects.rms.core.permissions import (
    full_permissions,
    get_effective_permissions,
    get_role_display_name,
)
from projects.rms.core.utils import (
    hash_password,
    now_utc,
    parse_object_id,
    slugify_business_name,
    verify_password,
)

router = Router(tags=["Auth"])


@router.post("/register")
def register(request, payload: RegisterIn):
    db = get_db()
    normalized_email = payload.email.lower().strip()

    if db.users.find_one({"email": normalized_email}, {"_id": 1}):
        raise HttpError(409, "An account with this email already exists")

    base_slug = slugify_business_name(payload.businessName)
    slug = base_slug
    suffix = 1
    while db.businesses.find_one({"slug": slug}, {"_id": 1}):
        slug = f"{base_slug}-{suffix}"
        suffix += 1

    now = now_utc()
    business_id = ObjectId()
    outlet_id = ObjectId()
    user_id = ObjectId()

    created_business = False
    try:
        business_doc = {
            "_id": business_id,
            "name": payload.businessName.strip(),
            "slug": slug,
            "businessType": payload.businessType,
            "modules": get_default_modules(payload.businessType),
            "currency": "INR",
            "plan": "TRIAL",
            "status": "ACTIVE",
            "createdAt": now,
            "updatedAt": now,
        }
        if payload.phone:
            business_doc["phone"] = payload.phone
        db.businesses.insert_one(business_doc)
        created_business = True

        outlet_doc = {
            "_id": outlet_id,
            "businessId": business_id,
            "name": payload.outletName.strip(),
            "taxRate": 5,
            "invoicePrefix": "INV",
            "isActive": True,
            "createdAt": now,
            "updatedAt": now,
        }
        if payload.phone:
            outlet_doc["phone"] = payload.phone
        db.outlets.insert_one(outlet_doc)

        user_doc = {
            "_id": user_id,
            "businessId": business_id,
            "outletId": outlet_id,
            "name": payload.ownerName.strip(),
            "email": normalized_email,
            "passwordHash": hash_password(payload.password),
            "role": "OWNER",
            "isActive": True,
            "createdAt": now,
            "updatedAt": now,
        }
        db.users.insert_one(user_doc)
    except Exception as exc:
        if created_business:
            db.users.delete_many({"businessId": business_id})
            db.outlets.delete_many({"businessId": business_id})
            db.businesses.delete_one({"_id": business_id})
        if isinstance(exc, HttpError):
            raise
        raise HttpError(500, "Registration failed") from exc

    auth_payload = AuthUser(
        userId=str(user_id),
        businessId=str(business_id),
        outletId=str(outlet_id),
        role="OWNER",
        email=normalized_email,
        name=user_doc["name"],
    )
    token = sign_jwt(auth_payload)

    response = JsonResponse(
        {
            "token": token,
            "user": {
                "id": str(user_id),
                "name": user_doc["name"],
                "email": user_doc["email"],
                "role": user_doc["role"],
                "roleName": "Owner",
                "businessId": str(business_id),
                "outletId": str(outlet_id),
            },
            "permissions": full_permissions(),
            "business": {
                "id": str(business_id),
                "name": business_doc["name"],
                "slug": business_doc["slug"],
                "businessType": business_doc["businessType"],
                "modules": business_doc["modules"],
                "plan": business_doc["plan"],
                "status": business_doc["status"],
            },
            "outlet": {
                "id": str(outlet_id),
                "name": outlet_doc["name"],
                "taxRate": outlet_doc["taxRate"],
                "invoicePrefix": outlet_doc["invoicePrefix"],
            },
        },
        status=201,
    )
    set_session_cookie(response, token)
    return response


@router.post("/login")
def login(request, payload: LoginIn):
    db = get_db()
    normalized_email = payload.email.lower().strip()

    user = db.users.find_one({"email": normalized_email})
    if not user or not user.get("isActive", True):
        raise HttpError(401, "Invalid email or password")

    if not verify_password(payload.password, user.get("passwordHash", "")):
        raise HttpError(401, "Invalid email or password")

    business_doc = None
    outlet_doc = None

    if user["role"] != "SUPER_ADMIN":
        if not user.get("businessId"):
            raise HttpError(403, "User is not linked to a business")

        business_doc = db.businesses.find_one({"_id": user["businessId"]})
        if not business_doc or business_doc.get("status") != "ACTIVE":
            raise HttpError(403, "Business account is suspended")

        if user.get("outletId"):
            outlet_doc = db.outlets.find_one({"_id": user["outletId"]})

    business_id_str = str(user["businessId"]) if user.get("businessId") else None
    outlet_id_str = str(user["outletId"]) if user.get("outletId") else None

    auth_payload = AuthUser(
        userId=str(user["_id"]),
        businessId=business_id_str,
        outletId=outlet_id_str,
        role=user["role"],
        email=user["email"],
        name=user["name"],
    )
    token = sign_jwt(auth_payload)

    response = JsonResponse(
        {
            "token": token,
            "user": {
                "id": str(user["_id"]),
                "name": user["name"],
                "email": user["email"],
                "role": user["role"],
                "roleName": get_role_display_name(db, business_id_str, user["role"]),
                "businessId": business_id_str,
                "outletId": outlet_id_str,
            },
            "permissions": get_effective_permissions(db, business_id_str, user["role"]),
            "business": (
                {
                    "id": str(business_doc["_id"]),
                    "name": business_doc["name"],
                    "slug": business_doc["slug"],
                    "businessType": business_doc.get("businessType", "DINE_IN"),
                    "modules": resolve_business_modules(business_doc),
                    "plan": business_doc.get("plan", "TRIAL"),
                    "status": business_doc.get("status", "ACTIVE"),
                }
                if business_doc
                else None
            ),
            "outlet": (
                {
                    "id": str(outlet_doc["_id"]),
                    "name": outlet_doc["name"],
                    "taxRate": outlet_doc.get("taxRate", 5),
                    "invoicePrefix": outlet_doc.get("invoicePrefix", "INV"),
                }
                if outlet_doc
                else None
            ),
        }
    )
    set_session_cookie(response, token)
    return response


@router.post("/logout")
def logout(request):
    response = JsonResponse({"ok": True})
    clear_session_cookie(response)
    return response


@router.get("/me", auth=JWTAuth())
def me(request):
    db = get_db()
    user_oid = parse_object_id(request.auth.userId, "userId")
    user = db.users.find_one({"_id": user_oid}, {"passwordHash": 0})
    if not user or not user.get("isActive", True):
        raise HttpError(401, "User not found or inactive")

    business = (
        db.businesses.find_one({"_id": user["businessId"]})
        if user.get("businessId")
        else None
    )
    if user["role"] != "SUPER_ADMIN" and (
        not business or business.get("status") != "ACTIVE"
    ):
        raise HttpError(403, "Business account is suspended")

    outlet = (
        db.outlets.find_one({"_id": user["outletId"]}) if user.get("outletId") else None
    )

    business_id_str = str(user["businessId"]) if user.get("businessId") else None
    return {
        "user": {
            "id": str(user["_id"]),
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
            "roleName": get_role_display_name(db, business_id_str, user["role"]),
            "businessId": business_id_str,
            "outletId": str(user["outletId"]) if user.get("outletId") else None,
        },
        "permissions": get_effective_permissions(db, business_id_str, user["role"]),
        "business": (
            {
                "id": str(business["_id"]),
                "name": business["name"],
                "slug": business["slug"],
                "businessType": business.get("businessType", "DINE_IN"),
                "modules": resolve_business_modules(business),
                "currency": business.get("currency", "INR"),
                "gstNumber": business.get("gstNumber"),
                "plan": business.get("plan", "TRIAL"),
                "status": business.get("status", "ACTIVE"),
            }
            if business
            else None
        ),
        "outlet": (
            {
                "id": str(outlet["_id"]),
                "name": outlet["name"],
                "address": outlet.get("address"),
                "phone": outlet.get("phone"),
                "taxRate": outlet.get("taxRate", 5),
                "invoicePrefix": outlet.get("invoicePrefix", "INV"),
            }
            if outlet
            else None
        ),
    }
