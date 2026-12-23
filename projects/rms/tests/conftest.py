import os
import sys
from pathlib import Path
import django
import pytest
from django.test import Client

RMS_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = RMS_ROOT.parent.parent
for import_root in (str(BACKEND_ROOT), str(RMS_ROOT)):
    if import_root not in sys.path:
        sys.path.insert(0, import_root)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "rms_project.settings")
django.setup()

from django.conf import settings  # noqa: E402
from projects.rms.core.db import ensure_indexes, get_client  # noqa: E402

TEST_DB_NAME = "foodu_saas_test"
settings.MONGODB_DB_NAME = TEST_DB_NAME
if not settings.JWT_SECRET:
    settings.JWT_SECRET = "test-jwt-secret-key-32-chars-min"


@pytest.fixture(autouse=True)
def clean_test_db():
    """Reset the dedicated test MongoDB database before and after each test."""
    client = get_client()
    client.drop_database(TEST_DB_NAME)
    db = client[TEST_DB_NAME]
    ensure_indexes(db)
    yield db
    client.drop_database(TEST_DB_NAME)


@pytest.fixture
def api_client() -> Client:
    return Client()
