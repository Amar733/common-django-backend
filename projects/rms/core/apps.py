from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "projects.rms"
    label = "rms_core"

    def ready(self):
        from projects.rms.core.db import get_db
        try:
            db = get_db()
            print(f"[RMS] MongoDB connected successfully. DB: {db.name}")
        except Exception as e:
            print(f"[RMS] MongoDB connection failed: {e}")
