from django.urls import path
from ninja import NinjaAPI

from projects.rms.api.admin import router as admin_router
from projects.rms.api.auth import router as auth_router
from projects.rms.api.operations import router as operations_router
from projects.rms.api.orders import router as orders_router
from projects.rms.api.tenant import router as tenant_router
from projects.rms.core.exceptions import register_exception_handlers
from projects.rms.core.utils import now_utc

api = NinjaAPI(
    title="Foodu RMS API",
    version="1.0.0",
    docs_url="/docs",
    urls_namespace="rms_api",
)
register_exception_handlers(api)


@api.get("/health", tags=["Health"])
def health(request):
    return {
        "ok": True,
        "service": "foodu-rms-django",
        "timestamp": now_utc().isoformat().replace("+00:00", "Z"),
    }


api.add_router("/auth", auth_router)
api.add_router("/admin", admin_router)
api.add_router("/tenant", tenant_router)
api.add_router("/tenant", orders_router)
api.add_router("/tenant", operations_router)

urlpatterns = [
    path("api/", api.urls),
]
