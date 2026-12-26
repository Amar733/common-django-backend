import threading
from datetime import timezone
from typing import Any
from bson import ObjectId
from django.conf import settings
from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.database import Database

_lock = threading.Lock()
_client: MongoClient | None = None
_client_uri: str | None = None
_ensured_dbs: set[str] = set()


def get_client() -> MongoClient:
    """Return a singleton PyMongo client for the configured MONGODB_URI."""
    global _client, _client_uri
    uri = settings.MONGODB_URI
    with _lock:
        if _client is None or _client_uri != uri:
            _client = MongoClient(
                uri,
                serverSelectionTimeoutMS=5000,
                tz_aware=True,
                tzinfo=timezone.utc,
            )
            _client_uri = uri
            _ensured_dbs.clear()
        return _client


def get_db() -> Database:
    """Return the active MongoDB database, ensuring indexes once per database."""
    db_name = settings.MONGODB_DB_NAME
    db = get_client()[db_name]
    if db_name not in _ensured_dbs:
        with _lock:
            if db_name not in _ensured_dbs:
                ensure_indexes(db)
                _ensured_dbs.add(db_name)
    return db


def ensure_indexes(db: Database | None = None) -> None:
    """Create all MongoDB indexes idempotently to match Mongoose schemas."""
    target = db if db is not None else get_client()[settings.MONGODB_DB_NAME]

    target.businesses.create_index([("slug", ASCENDING)], unique=True)
    target.outlets.create_index([("businessId", ASCENDING)])
    target.users.create_index([("email", ASCENDING)], unique=True)
    target.users.create_index([("businessId", ASCENDING)])
    target.categories.create_index([("businessId", ASCENDING), ("sortOrder", ASCENDING)])
    target.menuitems.create_index([("businessId", ASCENDING), ("categoryId", ASCENDING)])
    target.menuitems.create_index([("businessId", ASCENDING), ("barcode", ASCENDING)], sparse=True)
    target.menuitems.create_index([("businessId", ASCENDING), ("sku", ASCENDING)], sparse=True)
    target.menuitems.create_index(
        [("businessId", ASCENDING), ("variants.barcode", ASCENDING)], sparse=True
    )
    target.floorareas.create_index([("businessId", ASCENDING), ("outletId", ASCENDING)])
    target.diningtables.create_index([("businessId", ASCENDING), ("areaId", ASCENDING)])
    target.diningtables.create_index([("businessId", ASCENDING)])
    target.orders.create_index([("businessId", ASCENDING), ("createdAt", DESCENDING)])
    target.orders.create_index([("outletId", ASCENDING), ("orderNumber", ASCENDING)], unique=True)
    target.orders.create_index([("businessId", ASCENDING), ("status", ASCENDING)])
    target.customers.create_index([("businessId", ASCENDING), ("phone", ASCENDING)], unique=True)
    target.ingredients.create_index([("businessId", ASCENDING), ("name", ASCENDING)])
    target.stockmovements.create_index(
        [("businessId", ASCENDING), ("ingredientId", ASCENDING), ("createdAt", DESCENDING)]
    )


def get_next_order_sequence(db: Database, outlet_id: ObjectId) -> int:
    """Atomically increment per-outlet order sequence, seeding from existing order count if needed."""
    counter_key = f"order_seq:{str(outlet_id)}"
    existing_counter = db.counters.find_one({"_id": counter_key})
    if existing_counter is None:
        existing_count = db.orders.count_documents({"outletId": outlet_id})
        db.counters.update_one(
            {"_id": counter_key},
            {"$setOnInsert": {"seq": existing_count}},
            upsert=True,
        )

    doc: dict[str, Any] = db.counters.find_one_and_update(
        {"_id": counter_key},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return int(doc["seq"])
