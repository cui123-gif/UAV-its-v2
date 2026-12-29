"""Request correlation and operational logging for the API and worker."""
import json
import logging
from contextvars import ContextVar
from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

from fastapi import Request

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
logger = logging.getLogger("app.http")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        if correlation := request_id.get():
            data["request_id"] = correlation
        for key in ("job_id", "method", "route", "status", "duration_seconds",
                    "queue_seconds", "error_type", "count"):
            if key in record.__dict__:
                data[key] = record.__dict__[key]
        return json.dumps(data, ensure_ascii=False)


def configure_logging() -> None:
    namespace = logging.getLogger("app")
    if not namespace.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        namespace.addHandler(handler)
        namespace.setLevel(logging.INFO)
        namespace.propagate = False


def correlation_headers() -> dict[str, str]:
    correlation = request_id.get()
    return {"X-Request-ID": correlation} if correlation else {}


async def log_request(request: Request, call_next):
    correlation = uuid4().hex
    token = request_id.set(correlation)
    started = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = correlation
        status = response.status_code
        return response
    finally:
        route = getattr(request.scope.get("route"), "path", "unmatched")
        if route not in {"/api/health/live", "/api/health/ready"} or status >= 400:
            logger.info("http_request", extra={"method": request.method, "route": route,
                                               "status": status, "duration_seconds": perf_counter() - started})
        request_id.reset(token)
