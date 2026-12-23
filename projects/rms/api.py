from ninja import NinjaAPI

from projects.rms.apps.admin_api.router import router as admin_router
from projects.rms.apps.auth_api.router import router as auth_router
from projects.rms.apps.operations_api.router import router as operations_router
from projects.rms.apps.orders_api.router import router as orders_router
from projects.rms.apps.tenant_api.router import router as tenant_router
from projects.rms.core.exceptions import register_exception_handlers
from projects.rms.core.utils import now_utc

rms_api = NinjaAPI(
    title="Foodu RMS API",
    version="1.0.0",
    docs_url="/docs",
    urls_namespace="rms_api",
)
register_exception_handlers(rms_api)


@rms_api.get("/health", tags=["Health"])
def health(request):
    return {
        "ok": True,
        "service": "foodu-rms-django",
        "timestamp": now_utc().isoformat().replace("+00:00", "Z"),
    }


rms_api.add_router("/auth", auth_router)
rms_api.add_router("/admin", admin_router)
rms_api.add_router("/tenant", tenant_router)
rms_api.add_router("/tenant", orders_router)
rms_api.add_router("/tenant", operations_router)
