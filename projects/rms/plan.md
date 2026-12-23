# Step-by-Step Build Plan: `rms/` Backend (Django Ninja + MongoDB)

> **Instructions for AI / Developer (Kiro)**:
> Follow **Step 0 → Step 14** in exact order. Complete and verify each step before moving to the next.
> This service replaces/parallels `backend/` (Express + Mongoose) using **Django + Django Ninja + PyMongo**, keeping **100% API, JWT/Cookie, and MongoDB collection compatibility** with `source/` (Next.js) and `admin/` (React + Vite).

---

## Non-Negotiable Compatibility Rules (Read Before Step 0)
1. **MongoDB Collection Names** (must match existing Mongoose collections in `foodu_saas`):
   `businesses`, `outlets`, `users`, `categories`, `menuitems`, `floorareas`, `diningtables`, `orders`, `customers`, `ingredients`, `stockmovements` (plus a new `counters` collection for atomic order numbers).
2. **Error Response JSON Shape**:
   Every `4xx` / `5xx` response **must** return `{"error": "<message>"}` (matching `source/src/lib/api.ts` and `admin/src/lib/api.ts`). Do **not** return Django Ninja's default `{"detail": ...}`.
3. **Auth Cookie & JWT Format**:
   - Cookie name: `foodu_session` (`httponly=True`, `samesite="Lax"`, `path="/"`, `max_age=604800`, `secure=not DEBUG`).
   - Also accept `Authorization: Bearer <token>`.
   - Algorithm: `HS256` signed with `JWT_SECRET` (must match `source/.env.local` so Next.js `source/src/middleware.ts` Edge `jose` check passes).
   - JWT claims: `userId`, `businessId` (omit/null for `SUPER_ADMIN`), `outletId`, `role`, `email`, `name`, `exp`, `iat`.
4. **Password Hashing**:
   - Use `bcrypt` (`bcrypt.hashpw` / `bcrypt.checkpw` with cost `10`) so hashes are 100% compatible with `bcryptjs` in `backend/`.
5. **JSON Field Naming**:
   - Keep **camelCase** keys in all request/response payloads (`businessId`, `taxRate`, `inStock`, `kotStatus`, `orderNumber`, `totalAmount`, etc.) and serialize Mongo `_id` as `"id": str(doc["_id"])`.

---

## Step 0: Create Virtual Environment & Install Dependencies
**Goal**: Set up an isolated Python environment inside `rms/` and install required packages.

**Commands** (run in PowerShell inside `c:\New Folder\foodunextjs-10\foodunextjs-10\Foodu v1.0\rms`):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install django django-ninja pymongo pyjwt bcrypt django-cors-headers python-dotenv uvicorn pytest
pip freeze > requirements.txt
```

**Files to create**:
- `rms/.gitignore` — ignore `.venv/`, `__pycache__/`, `*.pyc`, `.env`, `.pytest_cache/`.
- `rms/.env.example`:
  ```env
  PORT=5001
  DEBUG=True
  DJANGO_SECRET_KEY=replace-with-django-secret-key
  MONGODB_URI=mongodb://localhost:27017/foodu_saas
  MONGODB_DB_NAME=foodu_saas
  JWT_SECRET=your-strong-32-char-secret-key
  CORS_ORIGINS=http://localhost:3000,http://localhost:5173
  ```
- Copy `.env.example` to `rms/.env` (ensure `JWT_SECRET` matches `source/.env.local` if running with Next.js).

**Verify**:
- `python -c "import django, ninja, pymongo, jwt, bcrypt; print('OK')"` prints `OK`.

---

## Step 1: Scaffold Django Project (Stateless, No SQL ORM)
**Goal**: Initialize `rms_project` without SQLite/Postgres dependency for business models.

**Commands**:
```powershell
django-admin startproject rms_project .
```

**Files to update/create**:
1. `rms/rms_project/settings.py`:
   - Load `.env` using `dotenv.load_dotenv()`.
   - Set `SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-insecure-key")`, `DEBUG = os.getenv("DEBUG", "True").lower() == "true"`.
   - `ALLOWED_HOSTS = ["*"]` (or configurable via env).
   - `INSTALLED_APPS`: keep only `corsheaders`, `core`, `apps.auth_api`, `apps.admin_api`, `apps.tenant_api`, `apps.orders_api`, `apps.operations_api` (remove `django.contrib.admin`, `auth`, `contenttypes`, `sessions`, `messages`, `staticfiles` unless needed for `/api/docs` static assets—if Swagger UI needs staticfiles locally, keep `django.contrib.staticfiles`).
   - `MIDDLEWARE`: put `corsheaders.middleware.CorsMiddleware` at the top, followed by `django.middleware.common.CommonMiddleware`. (Omit `CsrfViewMiddleware` and `SessionMiddleware` because auth uses stateless JWT in HTTP-only cookies/headers for SPA cross-origin calls.)
   - `DATABASES = {}` (no SQL DB needed).
   - CORS settings:
     ```python
     CORS_ALLOWED_ORIGINS = [
         o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",") if o.strip()
     ]
     CORS_ALLOW_CREDENTIALS = True
     ```
   - Custom settings:
     - `MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017/foodu_saas")`
     - `MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME", "foodu_saas")`
     - `JWT_SECRET = os.getenv("JWT_SECRET", "")`
     - `SESSION_COOKIE_NAME = "foodu_session"`
2. Create empty `__init__.py` packages:
   - `rms/core/__init__.py`
   - `rms/apps/__init__.py`
   - `rms/apps/auth_api/__init__.py`
   - `rms/apps/admin_api/__init__.py`
   - `rms/apps/tenant_api/__init__.py`
   - `rms/apps/orders_api/__init__.py`
   - `rms/apps/operations_api/__init__.py`

**Verify**:
- `python manage.py check` exits with 0 issues.

---

## Step 2: Implement MongoDB Connection & Indexes (`core/db.py`)
**Goal**: Provide a singleton PyMongo client and idempotent index creation matching Mongoose models.

**Create `rms/core/db.py`**:
1. Maintain module-level `_client: MongoClient | None = None`.
2. `get_client() -> MongoClient`: lazily instantiate `MongoClient(settings.MONGODB_URI)` if `_client is None`.
3. `get_db() -> Database`: return `get_client()[settings.MONGODB_DB_NAME]` (allow override via `settings.MONGODB_DB_NAME` so tests can swap to `foodu_saas_test`).
4. `ensure_indexes()`: create indexes idempotently:
   - `businesses`: `[("slug", ASCENDING)]` (`unique=True`)
   - `outlets`: `[("businessId", ASCENDING)]`
   - `users`: `[("email", ASCENDING)]` (`unique=True`), `[("businessId", ASCENDING)]`
   - `categories`: `[("businessId", ASCENDING), ("sortOrder", ASCENDING)]`
   - `menuitems`: `[("businessId", ASCENDING), ("categoryId", ASCENDING)]`
   - `floorareas`: `[("businessId", ASCENDING), ("outletId", ASCENDING)]`
   - `diningtables`: `[("businessId", ASCENDING), ("areaId", ASCENDING)]`, `[("businessId", ASCENDING)]`
   - `orders`: `[("businessId", ASCENDING), ("createdAt", DESCENDING)]`, `[("outletId", ASCENDING), ("orderNumber", ASCENDING)]` (`unique=True`), `[("businessId", ASCENDING), ("status", ASCENDING)]`
   - `customers`: `[("businessId", ASCENDING), ("phone", ASCENDING)]` (`unique=True`)
   - `ingredients`: `[("businessId", ASCENDING), ("name", ASCENDING)]`
   - `stockmovements`: `[("businessId", ASCENDING), ("ingredientId", ASCENDING)]`
5. `get_next_sequence(counter_key: str, min_seed: int = 0) -> int`:
   - Atomically increment a document in `db.counters` (`{"_id": counter_key}`) using `find_one_and_update(..., {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)`.
   - If migrating onto an existing DB where `counters` doesn't have `counter_key` yet, initialize `seq` to `max(existing_order_count, min_seed)` before incrementing so new `orderNumber`s never collide with existing ones.
6. Call `ensure_indexes()` once in `core/apps.py` (`CoreConfig.ready()`) wrapped safely so management commands or server startup ensure indexes exist.

**Verify**:
- Run `python -c "import os, django; os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'rms_project.settings'); django.setup(); from core.db import get_db; print(get_db().command('ping'))"` -> prints `{'ok': 1.0}`.

---

## Step 3: Implement Helpers & Custom Exception Handlers (`core/utils.py`, `core/exceptions.py`)
**Goal**: Standardize `ObjectId` parsing, timestamps, slugs, and `{"error": "..."}` JSON error responses.

**Create `rms/core/utils.py`**:
- `now_utc() -> datetime`: returns `datetime.now(timezone.utc)`.
- `parse_object_id(value: str, field_name: str = "id") -> ObjectId`: validates `ObjectId.is_valid(value)`, raises `HttpError(400, f"Invalid {field_name}")` if invalid.
- `slugify_business_name(name: str) -> str`: lowercase, strip, replace `[^a-z0-9]+` with `-`, strip leading/trailing `-`, fallback `"restaurant"`.
- `hash_password(password: str) -> str`: `bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")`.
- `verify_password(password: str, password_hash: str) -> bool`: `bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))`.

**Create `rms/core/exceptions.py`**:
- Export `register_exception_handlers(api: NinjaAPI) -> None`:
  1. `HttpError`: return `api.create_response(request, {"error": exc.message}, status=exc.status_code)`.
  2. `ninja.errors.ValidationError`: extract first issue message from `exc.errors` (e.g., `exc.errors[0].get("msg", "Invalid request payload")`) and return `api.create_response(request, {"error": msg}, status=400)`.
  3. `ninja.errors.AuthenticationError`: return `api.create_response(request, {"error": "Authentication required"}, status=401)`.
  4. `bson.errors.InvalidId`: return `api.create_response(request, {"error": "Invalid resource ID"}, status=400)`.
  5. `Exception`: log traceback and return `api.create_response(request, {"error": "Internal server error"}, status=500)`.

**Verify**:
- Unit-check `hash_password` / `verify_password` and `parse_object_id` with a quick Python one-liner.

---

## Step 4: Implement JWT Auth, RBAC & Tenant Scoping (`core/auth.py`)
**Goal**: Replicate `auth.ts`, `requireRole.ts`, and `tenantScope.ts` from `backend/`.

**Create `rms/core/auth.py`**:
1. `AuthUser` Pydantic model / dataclass:
   - `userId: str`
   - `businessId: str | None = None`
   - `outletId: str | None = None`
   - `role: Literal["SUPER_ADMIN", "OWNER", "MANAGER", "CASHIER", "CHEF", "WAITER"]`
   - `email: str`
   - `name: str`
2. `sign_jwt(payload: AuthUser) -> str`:
   - Build claims dict (include `businessId`/`outletId` only if truthy, plus `iat` and `exp = now + 7 days`).
   - Encode with `jwt.encode(claims, settings.JWT_SECRET, algorithm="HS256")` (raise error if `JWT_SECRET` empty).
3. `set_session_cookie(response, token: str)` & `clear_session_cookie(response)`:
   - Set/delete `settings.SESSION_COOKIE_NAME` (`"foodu_session"`) with `httponly=True`, `samesite="Lax"`, `secure=not settings.DEBUG`, `max_age=7*24*60*60`, `path="/"`.
4. `extract_token(request) -> str | None`:
   - Read `request.COOKIES.get("foodu_session")` first; else parse `Authorization: Bearer <token>`.
5. `JWTAuth` (subclass `ninja.security.HttpBearer` or `APIKeyCookie` / custom `AuthBase`):
   - Override `authenticate` / `__call__(self, request)` so it checks **both** cookie and Bearer header.
   - If no token -> return `None` (triggers `401` `{"error": "Authentication required"}`).
   - Decode JWT with `jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])`; on failure raise `HttpError(401, "Invalid or expired session")`.
   - Return `AuthUser(**decoded)`.
6. `TenantAuth(JWTAuth)`:
   - Calls `super().__call__(request)`.
   - If `not user.businessId`: raise `HttpError(403, "Tenant business context required")`.
   - Look up `db.businesses.find_one({"_id": parse_object_id(user.businessId)}, {"status": 1})`.
   - If not found: raise `HttpError(403, "Business not found")`.
   - If `business.get("status") != "ACTIVE"`: raise `HttpError(403, "Business account is suspended")`.
   - Return `user`.
7. `require_roles(request, *allowed_roles: str) -> AuthUser`:
   - Verify `request.auth` exists (`401`) and `request.auth.role in allowed_roles` (`403`, `"Insufficient permissions"`).

**Verify**:
- Test `sign_jwt` -> `jwt.decode` roundtrip in Python.

---

## Step 5: Wire Root `NinjaAPI` & Health Endpoint (`rms_project/urls.py`)
**Goal**: Mount Django Ninja at `/api/` and expose `GET /api/health`.

**Update `rms/rms_project/urls.py`**:
1. Instantiate `api = NinjaAPI(title="Foodu RMS API", version="1.0.0", docs_url="/docs")`.
2. Call `register_exception_handlers(api)`.
3. Add `@api.get("/health")`:
   ```python
   def health(request):
       return {
           "ok": True,
           "service": "foodu-rms-django",
           "timestamp": now_utc().isoformat().replace("+00:00", "Z"),
       }
   ```
4. Expose `urlpatterns = [path("api/", api.urls)]`.

**Verify**:
- Run `python manage.py runserver 5001` and visit `http://localhost:5001/api/health` and `http://localhost:5001/api/docs`.

---

## Step 6: Build Auth Endpoints (`apps/auth_api/`)
**Goal**: Implement `/api/auth/register`, `/api/auth/login`, `/api/auth/logout`, `/api/auth/me`.

**Create `rms/apps/auth_api/schemas.py`**:
- `RegisterIn`: `businessName` (min 2), `outletName` (min 2), `businessType` (`DINE_IN|CAFE|QSR|CLOUD_KITCHEN`, default `DINE_IN`), `ownerName` (min 2), `email` (email), `phone` (optional, min 6), `password` (min 6).
- `LoginIn`: `email` (email), `password` (min 1).

**Create `rms/apps/auth_api/router.py`** (`router = Router(tags=["Auth"])`):
1. `POST /register`:
   - Normalize `email = data.email.lower().strip()`.
   - If `db.users.find_one({"email": normalized_email})`: raise `HttpError(409, "An account with this email already exists")`.
   - Generate unique `slug` using `slugify_business_name` + `-1`, `-2`, ... loop against `db.businesses`.
   - Insert `businesses` doc (`currency: "INR"`, `plan: "TRIAL"`, `status: "ACTIVE"`, timestamps).
   - Inside `try/except`: insert `outlets` doc (`taxRate: 5`, `invoicePrefix: "INV"`, `isActive: True`) and `users` doc (`role: "OWNER"`, `passwordHash: hash_password(data.password)`, `isActive: True`).
   - On failure: delete created `users`, `outlets`, `businesses` docs for `created_business_id` and re-raise `500`.
   - Sign JWT, build `JsonResponse({...}, status=201)`, call `set_session_cookie(response, token)`.
2. `POST /login`:
   - Find user by `email.lower().strip()`.
   - Reject if missing, `not user.get("isActive")`, or `not verify_password(...)` with `HttpError(401, "Invalid email or password")`.
   - If `user["role"] != "SUPER_ADMIN"`: verify `user.get("businessId")` (`403`), fetch `Business`, reject if missing or `status != "ACTIVE"` (`403`, `"Business account is suspended"`), fetch `Outlet` if `outletId` exists.
   - Sign JWT, build `JsonResponse({...})`, call `set_session_cookie(response, token)`.
3. `POST /logout`:
   - Build `JsonResponse({"ok": True})`, call `clear_session_cookie(response)`.
4. `GET /me` (`auth=JWTAuth()`):
   - Load fresh user from `db.users` by `request.auth.userId`; reject if missing/inactive (`401`).
   - Load `Business` and `Outlet`; if `user["role"] != "SUPER_ADMIN"` and (`not business` or `business["status"] != "ACTIVE"`), raise `HttpError(403, "Business account is suspended")`.
   - Return `user`, `business` (include `currency`, `gstNumber`), `outlet` (include `address`, `phone`).

**Mount in `rms_project/urls.py`**: `api.add_router("/auth", auth_router)`.

**Verify**:
- Test `POST /api/auth/register`, `GET /api/auth/me`, `POST /api/auth/logout`, `POST /api/auth/login` via `/api/docs` or `curl`.

---

## Step 7: Build Super Admin Endpoints (`apps/admin_api/`)
**Goal**: Implement `/api/admin/*` endpoints for the React + Vite Super Admin portal.

**Create `rms/apps/admin_api/schemas.py`**:
- `StatusPatchIn`: `status: Literal["ACTIVE", "SUSPENDED"]`
- `PlanPatchIn`: `plan: Literal["TRIAL", "STARTER", "GROWTH", "ENTERPRISE"]`

**Create `rms/apps/admin_api/router.py`** (`router = Router(auth=JWTAuth(), tags=["Super Admin"])`):
Every endpoint calls `require_roles(request, "SUPER_ADMIN")`:
1. `GET /stats`:
   - Count `businesses` (total, `ACTIVE`, `SUSPENDED`), `outlets`, `users` (`role != "SUPER_ADMIN"`), and latest 5 `businesses` sorted by `createdAt` desc (`recentSignups`).
2. `GET /businesses` (query params: `search=""`, `status=""`, `plan=""`, `page=1`, `limit=20`):
   - Clamp `page >= 1`, `1 <= limit <= 100`.
   - Build filter: `$or` regex (`re.escape(search)`, `i`) on `name`/`slug`, plus optional `status` and `plan`.
   - Query paginated `businesses` + `count_documents(filter)`.
   - Aggregate `outletCount` (`db.outlets.aggregate`) and `userCount` (`db.users.aggregate`) for the page's `businessIds`.
   - Return `{ businesses, total, page, limit }`.
3. `GET /businesses/{id}`:
   - Fetch `Business` (`404` if missing), its `outlets`, and its `users` (projecting out `passwordHash`).
4. `PATCH /businesses/{id}/status`:
   - `find_one_and_update` `status` + `updatedAt`, return `{ business: { id, name, status } }` (`404` if missing).
5. `PATCH /businesses/{id}/plan`:
   - `find_one_and_update` `plan` + `updatedAt`, return `{ business: { id, name, plan } }` (`404` if missing).

**Mount in `rms_project/urls.py`**: `api.add_router("/admin", admin_router)`.

**Verify**:
- Log in as `SUPER_ADMIN` and test `/api/admin/stats` and `/api/admin/businesses`.

---

## Step 8: Build Tenant Catalog, Floor & Settings Endpoints (`apps/tenant_api/`)
**Goal**: Implement `/api/tenant/overview`, `categories`, `menu-items`, `areas`, `tables`, and `settings`.

**Create `rms/apps/tenant_api/schemas.py`**:
- `CategoryIn`, `CategoryPatchIn`
- `MenuItemVariantSchema` (`name`, `priceDelta`), `MenuItemIn`, `MenuItemPatchIn`, `StockToggleIn`
- `AreaIn`, `TableIn`, `TablePatchIn`
- `SettingsPatchIn` (`businessName?`, `phone?`, `gstNumber?`, `currency?`, `outletName?`, `address?`, `taxRate?` 0..100, `invoicePrefix?`)

**Create `rms/apps/tenant_api/router.py`** (`router = Router(auth=TenantAuth(), tags=["Tenant"])`):
1. `GET /overview`: return `{ categoryCount, menuCount, tableCount }` filtered by `businessId`.
2. **Categories**:
   - `GET /categories` (sorted `sortOrder: 1, createdAt: 1`)
   - `POST /categories` (`201`, `{ category: ... }`)
   - `PATCH /categories/{id}` (`404` if not in `businessId`)
   - `DELETE /categories/{id}` (`{ ok: True }`)
3. **Menu Items**:
   - `GET /menu-items` (optional `?categoryId=`, sorted `createdAt: -1`)
   - `POST /menu-items` (`201`, validate `categoryId` as `ObjectId`, `{ item: ... }`)
   - `PATCH /menu-items/{id}` (`{ item: ... }`)
   - `PATCH /menu-items/{id}/stock` (`{ id, inStock }`)
   - `DELETE /menu-items/{id}` (`{ ok: True }`)
4. **Floor Areas & Tables**:
   - `GET /areas` (sorted `createdAt: 1`)
   - `POST /areas` (resolve `outletId` from `request.auth.outletId` or first `Outlet` for `businessId`; `201`)
   - `DELETE /areas/{id}` (delete `FloorArea`, then `db.diningtables.delete_many({"areaId": area_oid, "businessId": biz_oid})`)
   - `GET /tables` (optional `?areaId=`, sorted `tableNumber: 1`)
   - `POST /tables` (`201`, `{ table: ... }`)
   - `PATCH /tables/{id}` (if `status == "AVAILABLE"`, also set `activeOrderId = None`)
   - `DELETE /tables/{id}` (`{ ok: True }`)
5. **Settings**:
   - `GET /settings`: fetch `Business` and `Outlet`, return `{ business, outlet }`.
   - `PATCH /settings`: call `require_roles(request, "OWNER", "MANAGER")`; update `Business` and `Outlet` fields (`businessName -> name`, `outletName -> name`, etc.).

**Mount in `rms_project/urls.py`**: `api.add_router("/tenant", tenant_router)`.

**Verify**:
- Create a category, menu item with variant, floor area, table, and update settings via `/api/docs`.

---

## Step 9: Build Orders, POS & KDS Endpoints (`apps/orders_api/`)
**Goal**: Implement POS order creation, settlement, cancellation, and Kitchen Display System (KDS).

**Create `rms/apps/orders_api/schemas.py`**:
- `OrderItemIn`: `menuItemId`, `name`, `variantName?`, `quantity` (int >= 1), `unitPrice` (float >= 0), `notes?`
- `CreateOrderIn`: `orderType` (`DINE_IN|TAKEAWAY|DELIVERY`, default `DINE_IN`), `tableId?`, `discountAmount` (>= 0, default 0), `items` (min length 1)
- `PaymentIn`: `method` (`CASH|CARD|UPI`), `amount` (>= 0), `reference?`
- `SettleOrderIn`: `payments` (min length 1)
- `KotStatusIn`: `kotStatus` (`PENDING|PREPARING|READY|SERVED`)

**Create `rms/apps/orders_api/router.py`** (`router = Router(auth=TenantAuth(), tags=["Orders & KDS"])`):
1. `GET /orders`: optional `?status=`; sorted `createdAt: -1`, limit `100`.
2. `POST /orders`:
   - Resolve `Outlet` (`request.auth.outletId` or first outlet of business; `400` if missing).
   - Fetch all `MenuItem`s matching `menuItemIds` and `businessId` in one `$in` query.
   - For each requested item:
     - Check existence (`400`, `f"Menu item not found: {item.name}"`).
     - Check `inStock` (`400`, `f"{db_item['name']} is currently out of stock"`).
     - Compute authoritative `unitPrice = max(0, db_item["price"] + variant_delta)` where `variant_delta` comes from matching `variantName` in `db_item.get("variants", [])`.
     - Build subdoc with `_id: ObjectId()`, `menuItemId`, `name`, `variantName`, `quantity`, `unitPrice`, `notes`, `kotStatus: "PENDING"`.
   - If `tableId`: verify table exists in `businessId` (`400` if not).
   - Compute `subtotal`, `taxable = max(0, subtotal - discountAmount)`, `taxAmount = round((taxable * taxRate) / 100, 2)`, `totalAmount = round(taxable + taxAmount, 2)`.
   - Generate `orderNumber` via `get_next_sequence(f"order_seq:{outlet['_id']}")` formatted `f"{prefix}-{seq:04d}"` (loop guard if collision exists).
   - Insert `Order` with `status="KOT_SENT"`, `payments=[]`, `closedAt=None`, timestamps.
   - If `tableId`: update `DiningTable` (`status="OCCUPIED"`, `activeOrderId=order_id`).
   - Return `201` `{ order: ... }`.
3. `POST /orders/{id}/settle`:
   - Fetch order scoped to `businessId` (`404`).
   - Reject if `status in ("PAID", "CANCELLED")` (`400`).
   - Check `sum(p.amount for p in payments) + 0.01 >= order["totalAmount"]` (`400`, `"Payment amount is less than order total"`).
   - Update `payments` (with `paidAt=now_utc()`), `status="PAID"`, `closedAt=now_utc()`.
   - If `order.get("tableId")`: reset `DiningTable` (`status="AVAILABLE"`, `activeOrderId=None`).
   - Return `{ ok: True, status: "PAID", orderNumber: order["orderNumber"] }`.
4. `PATCH /orders/{id}/cancel`:
   - Call `require_roles(request, "OWNER", "MANAGER")`.
   - Update `status="CANCELLED"`, `closedAt=now_utc()` (`404` if missing).
   - If `order.get("tableId")`: reset `DiningTable` (`status="AVAILABLE"`, `activeOrderId=None`).
   - Return `{ ok: True, status: "CANCELLED" }`.
5. `GET /kds`:
   - Query `orders` where `businessId == biz_oid`, `status in ["OPEN", "KOT_SENT", "BILLED"]`, `items.kotStatus in ["PENDING", "PREPARING", "READY"]`, sorted `createdAt: 1`.
   - Return `{ tickets: [...] }` with each ticket's `items` filtered to `kotStatus in ("PENDING", "PREPARING", "READY")`.
6. `PATCH /kds/{orderId}/items/{itemId}`:
   - Positional update `db.orders.find_one_and_update({"_id": order_oid, "businessId": biz_oid, "items._id": item_oid}, {"$set": {"items.$.kotStatus": body.kotStatus, "updatedAt": now_utc()}})`.
   - `404` if not found; else `{ ok: True, kotStatus: body.kotStatus }`.

**Mount in `rms_project/urls.py`**: `api.add_router("/tenant", orders_router)`.

**Verify**:
- Place a `DINE_IN` order on a table -> verify table becomes `OCCUPIED`, order appears in `GET /api/tenant/kds`, advance `kotStatus` -> `READY`, settle order -> table returns to `AVAILABLE`.

---

## Step 10: Build Operations Endpoints (`apps/operations_api/`)
**Goal**: Implement Inventory, Staff, Reports Summary, and Customers.

**Create `rms/apps/operations_api/schemas.py`**:
- `IngredientIn` (`name`, `unit="kg"`, `currentStock=0`, `minThreshold=5`, `costPerUnit=0`)
- `AdjustStockIn` (`type: Literal["PURCHASE", "WASTAGE", "ADJUSTMENT"]`, `quantity: float`, `notes?`)
- `StaffIn` (`name` min 2, `email`, `password` min 6, `role: Literal["MANAGER", "CASHIER", "CHEF", "WAITER"]`)
- `StaffStatusIn` (`isActive: bool`)
- `CustomerIn` & `CustomerPatchIn` (`name`, `phone` min 5, `email?`, `loyaltyPoints=0`, `totalVisits=0`, `totalSpent=0`, `notes?`)

**Create `rms/apps/operations_api/router.py`** (`router = Router(auth=TenantAuth(), tags=["Operations"])`):
1. **Inventory**:
   - `GET /inventory` (sorted `name: 1`, include `isLow = currentStock <= minThreshold`).
   - `POST /inventory` (`201`, `{ ingredient: ... }`).
   - `POST /inventory/{id}/adjust`:
     - Validate finite `quantity`; if `type != "ADJUSTMENT"` and `quantity <= 0` -> `400`.
     - `delta = -abs(quantity)` if `type == "WASTAGE"` else `quantity`.
     - Clamp `new_stock = max(0, ing["currentStock"] + delta)`, update `Ingredient`, insert `StockMovement`.
     - Return `{ id, currentStock, isLow }`.
2. **Staff** (all 3 endpoints call `require_roles(request, "OWNER", "MANAGER")`):
   - `GET /staff` (`businessId == biz_oid`, `role != "SUPER_ADMIN"`, sorted `createdAt: -1`, exclude `passwordHash`).
   - `POST /staff` (check unique email `409`, `hash_password`, `201`).
   - `PATCH /staff/{id}` (`_id`, `businessId`, `role != "OWNER"`, update `isActive`, return `{ id, isActive }`).
3. **Reports**:
   - `GET /reports/summary` (query params: `from_date: str | None = Query(None, alias="from")`, `to_date: str | None = Query(None, alias="to")`):
     - Match `businessId == biz_oid`, `status == "PAID"`, plus optional `createdAt` `$gte`/`$lte` parsed from ISO strings.
     - Aggregate totals (`orderCount`, `totalRevenue`, `totalGst`, `avgOrderValue`), `paymentBreakdown: {"CASH": 0, "UPI": 0, "CARD": 0}`, and `topItems` (top 10 by `quantity` desc).
4. **Customers**:
   - `GET /customers` (optional `?search=`, escaped case-insensitive regex across `name`, `phone`, `email`, sorted `updatedAt: -1`, limit `200`).
   - `POST /customers` (check duplicate `(businessId, phone)` -> `409`, `201`).
   - `PATCH /customers/{id}` (duplicate phone check excluding `_id`, update fields).
   - `DELETE /customers/{id}` (`{ ok: True }`).

**Mount in `rms_project/urls.py`**: `api.add_router("/tenant", operations_router)`.

**Verify**:
- Test inventory adjustment, staff creation, `GET /api/tenant/reports/summary`, and customer search/CRUD.

---

## Step 11: Create Django Seed Management Commands (`core/management/commands/`)
**Goal**: Replicate `seedAdmin.ts` and `seedData.ts` as standard Django commands.

**Create**:
1. `rms/core/management/commands/seed_admin.py`:
   - Upsert `SUPER_ADMIN` user using env vars `SUPER_ADMIN_EMAIL` (default `admin@gmail.com`), `SUPER_ADMIN_PASSWORD` (default `123456`), `SUPER_ADMIN_NAME` (default `Foodu Super Admin`) with `hash_password`.
2. `rms/core/management/commands/seed_demo.py`:
   - Ensure `SUPER_ADMIN` exists.
   - Create/find `Spice Garden Kitchen` (`slug="spice-garden-kitchen"`), `Indiranagar Flagship` outlet (`invoicePrefix="SG"`, `taxRate=5`), and staff accounts (`owner@spicegarden.in`, `manager@spicegarden.in`, `cashier@spicegarden.in`, `chef@spicegarden.in` with password `Demo@12345`).
   - For Spice Garden Kitchen (and any empty existing tenant business), seed floor areas (`Main Dining`, `Rooftop Patio`), 6 tables (`T1`–`T4`, `R1`–`R2`), 4 categories, 12 menu items, 5 ingredients + initial `PURCHASE` stock movements, 2 `PAID` orders, and 1 active `KOT_SENT` order on `T1` (`OCCUPIED`).

**Verify**:
```powershell
python manage.py seed_admin
python manage.py seed_demo
```

---

## Step 12: Write Automated Test Suite (`rms/tests/`)
**Goal**: Verify every endpoint, RBAC rule, tenant isolation boundary, and order/KDS/inventory invariant.

**Create `rms/tests/`**:
1. `conftest.py`: point `settings.MONGODB_DB_NAME` to `"foodu_saas_test"`, clear collections before/after each test, provide `ninja.testing.TestClient` helper and auth header/cookie fixtures.
2. `test_auth.py`: register, duplicate email `409`, login, wrong password `401`, suspended business `403`, `/me`, logout.
3. `test_admin.py`: non-super-admin blocked `403`, stats counts, business search/pagination, suspend/activate & plan update.
4. `test_tenant_catalog.py`: cross-tenant isolation (Tenant A cannot access/delete Tenant B items), category/menu/area/table CRUD, cascade delete on area, settings RBAC.
5. `test_orders_kds.py`: authoritative server pricing + variant delta, out-of-stock rejection, table `OCCUPIED` -> `AVAILABLE` on settle/cancel, underpayment rejection, KDS filtering & item status update.
6. `test_operations.py`: stock adjust clamping & movement logging, staff RBAC & owner protection, reports summary math & date filter, customer duplicate phone `409`.

**Verify**:
```powershell
pytest -v
```
All tests must pass with zero failures.

---

## Step 13: End-to-End Integration Verification with `source/` & `admin/`
**Goal**: Confirm the existing Next.js and React/Vite frontends run seamlessly against `rms/`.

1. Stop `backend/` (Node/Express) if running on port `5000`/`5001`.
2. Ensure `rms/.env` has the same `JWT_SECRET` as `source/.env.local`.
3. Start `rms/`:
   ```powershell
   python manage.py runserver 0.0.0.0:5001
   ```
4. Point `source/.env.local` (`NEXT_PUBLIC_API_URL=http://localhost:5001`) and `admin/.env` (`VITE_API_URL=http://localhost:5001`).
5. Smoke test in browser:
   - `admin/` (`http://localhost:5173`): log in as Super Admin, view stats/businesses, toggle plan/status.
   - `source/` (`http://localhost:3000`): register a new restaurant or log in as `owner@spicegarden.in` / `Demo@12345`, verify `/dashboard` routes pass Next.js Edge middleware, place a POS order, update KDS ticket, settle payment, adjust inventory, and check Reports & Customers.

---

## Quick Endpoint Parity Checklist
- [ ] `GET /api/health`
- [ ] `POST /api/auth/register` | `POST /api/auth/login` | `POST /api/auth/logout` | `GET /api/auth/me`
- [ ] `GET /api/admin/stats` | `GET /api/admin/businesses` | `GET /api/admin/businesses/{id}` | `PATCH .../status` | `PATCH .../plan`
- [ ] `GET /api/tenant/overview`
- [ ] `GET/POST/PATCH/DELETE /api/tenant/categories*`
- [ ] `GET/POST/PATCH/DELETE /api/tenant/menu-items*` + `PATCH /api/tenant/menu-items/{id}/stock`
- [ ] `GET/POST/DELETE /api/tenant/areas*`
- [ ] `GET/POST/PATCH/DELETE /api/tenant/tables*`
- [ ] `GET/PATCH /api/tenant/settings`
- [ ] `GET/POST /api/tenant/orders` | `POST /api/tenant/orders/{id}/settle` | `PATCH /api/tenant/orders/{id}/cancel`
- [ ] `GET /api/tenant/kds` | `PATCH /api/tenant/kds/{orderId}/items/{itemId}`
- [ ] `GET/POST /api/tenant/inventory` | `POST /api/tenant/inventory/{id}/adjust`
- [ ] `GET/POST/PATCH /api/tenant/staff*`
- [ ] `GET /api/tenant/reports/summary`
- [ ] `GET/POST/PATCH/DELETE /api/tenant/customers*`
