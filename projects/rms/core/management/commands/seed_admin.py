import os
from bson import ObjectId
from django.core.management.base import BaseCommand
from pymongo import ReturnDocument

from projects.rms.core.db import get_db
from projects.rms.core.utils import hash_password, now_utc


class Command(BaseCommand):
    help = "Upsert the initial SUPER_ADMIN user in MongoDB."

    def handle(self, *args, **options):
        db = get_db()
        email = os.getenv("SUPER_ADMIN_EMAIL", "admin@gmail.com").strip().lower()
        password = os.getenv("SUPER_ADMIN_PASSWORD", "123456")
        name = os.getenv("SUPER_ADMIN_NAME", "Foodu Super Admin")
        now = now_utc()

        admin = db.users.find_one_and_update(
            {"email": email},
            {
                "$set": {
                    "name": name,
                    "email": email,
                    "passwordHash": hash_password(password),
                    "role": "SUPER_ADMIN",
                    "isActive": True,
                    "updatedAt": now,
                },
                "$setOnInsert": {
                    "_id": ObjectId(),
                    "createdAt": now,
                },
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded SUPER_ADMIN: {admin['email']} (id: {str(admin['_id'])})"
            )
        )
