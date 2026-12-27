import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-insecure-django-secret-key")
DEBUG = os.getenv("DEBUG", "True").lower() in ("true", "1", "yes")

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv("ALLOWED_HOSTS", "*").split(",")
    if h.strip()
]

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "corsheaders",
    "projects.rms.core.apps.CoreConfig",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "rms_project.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": []},
    },
]

WSGI_APPLICATION = "rms_project.wsgi.application"
ASGI_APPLICATION = "rms_project.asgi.application"

# Stateless MongoDB backend: SQL ORM is not used for RMS models.
DATABASES: dict = {}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",")
    if origin.strip()
]
CORS_ALLOW_CREDENTIALS = True

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017/foodu_saas")
MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME", "foodu_saas")
JWT_SECRET = os.getenv("JWT_SECRET", "")
SESSION_COOKIE_NAME = "foodu_session"
RMS_SESSION_COOKIE_SAMESITE = os.getenv(
    "SESSION_COOKIE_SAMESITE",
    "Lax" if DEBUG else "None",
)
RMS_SESSION_COOKIE_SECURE = (not DEBUG) or (RMS_SESSION_COOKIE_SAMESITE.lower() == "none")
PORT = int(os.getenv("PORT", "5001"))
