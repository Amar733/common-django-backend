import logging
from bson.errors import InvalidId
from ninja import NinjaAPI
from ninja.errors import AuthenticationError, HttpError, ValidationError

logger = logging.getLogger(__name__)


def register_exception_handlers(api: NinjaAPI) -> None:
    """Register exception handlers emitting {"error": "..."} for frontend compatibility."""

    @api.exception_handler(HttpError)
    def handle_http_error(request, exc: HttpError):
        return api.create_response(request, {"error": exc.message}, status=exc.status_code)

    @api.exception_handler(ValidationError)
    def handle_validation_error(request, exc: ValidationError):
        msg = "Invalid request payload"
        if exc.errors:
            first = exc.errors[0]
            raw_msg = str(first.get("msg", msg))
            if raw_msg.startswith("Value error, "):
                raw_msg = raw_msg[len("Value error, "):]
            loc = [str(part) for part in first.get("loc", []) if part not in ("body", "query", "path")]
            msg = f"{loc[-1]}: {raw_msg}" if loc and raw_msg == "Field required" else raw_msg
        return api.create_response(request, {"error": msg}, status=400)

    @api.exception_handler(AuthenticationError)
    def handle_auth_error(request, exc: AuthenticationError):
        return api.create_response(request, {"error": "Authentication required"}, status=401)

    @api.exception_handler(InvalidId)
    def handle_invalid_id(request, exc: InvalidId):
        return api.create_response(request, {"error": "Invalid resource ID"}, status=400)

    @api.exception_handler(Exception)
    def handle_unexpected_error(request, exc: Exception):
        logger.exception("Unhandled API error: %s", exc)
        return api.create_response(request, {"error": "Internal server error"}, status=500)
