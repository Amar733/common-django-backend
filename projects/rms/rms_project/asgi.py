import os
import sys
from pathlib import Path
from django.core.asgi import get_asgi_application

BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "rms_project.settings")
application = get_asgi_application()
