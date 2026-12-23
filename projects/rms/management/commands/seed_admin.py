import os
from bson import ObjectId
from django.core.management.base import BaseCommand, CommandError
from pymongo import ReturnDocument

from projects.rms.core.db import get_db
from projects.rms.core.utils import hash_password, now_utc


class Command(BaseCommand):
    help = "Upsert the initial SUPER_ADMIN user in MongoDB."

    def add_arguments(self, parser):
        parser.add_argument("--email", help="SUPER_ADMIN email")
        parser.add_argument("--password", help="SUPER_ADMIN password")
        parser.add_argument("--name", help="SUPER_ADMIN display name")

    def handle(self, *args, **options):
        db = get_db()
        email = (
            options.get("email")
            or os.getenv("SUPER_ADMIN_EMAIL", "admin@gmail.com")
        ).strip().lower()
        password = options.get("password") or os.getenv(
            "SUPER_ADMIN_PASSWORD", "123456"
        )
        name = (
            options.get("name")
            or os.getenv("SUPER_ADMIN_NAME", "Foodu Super Admin")
        ).strip()

        if not email:
            raise CommandError("--email cannot be empty")
        if "@" not in email:
            raise CommandError("--email must be a valid email address")
        if len(password) < 6:
            raise CommandError("--password must be at least 6 characters")
        if not name:
            raise CommandError("--name cannot be empty")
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
