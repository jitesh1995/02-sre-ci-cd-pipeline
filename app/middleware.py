"""Per-request middleware: request ID, access log and RED metrics."""

import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from app.logging_config import request_id_var
from app.metrics import Metrics

logger = logging.getLogger("app.access")

REQUEST_ID_HEADER = "X-Request-ID"
# Client-supplied IDs end up in logs and response headers, so only accept a
# short, boring token; anything else is replaced with a fresh ID.
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _route_template(request: Request) -> str:
    """Return the matched route pattern, e.g. ``/api/v1/incidents/{incident_id}``.

    Starlette stores the matched route in the ASGI scope during routing, so
    this must be called *after* ``call_next``. Labelling metrics with the raw
    path would create one time series per incident ID (unbounded cardinality),
    which can take Prometheus down. Unmatched paths (404s, scanners) are
    collapsed into a single label.
    """
    route = request.scope.get("route")
    return str(getattr(route, "path", "unmatched"))


def build_observability_middleware(
    metrics: Metrics,
) -> Callable[[Request, Callable[[Request], Awaitable[Response]]], Awaitable[Response]]:
    async def observability_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Reuse an ID from an upstream proxy/load balancer so one request can be
        # traced across services; otherwise mint a new one.
        incoming = request.headers.get(REQUEST_ID_HEADER, "")
        request_id = incoming if _VALID_REQUEST_ID.match(incoming) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers[REQUEST_ID_HEADER] = request_id
            return response
        finally:
            duration = time.perf_counter() - start
            route = _route_template(request)
            # /metrics scrapes every 15-30 s would drown out real traffic.
            if route != "/metrics":
                metrics.requests_total.labels(request.method, route, str(status)).inc()
                metrics.request_duration.labels(request.method, route).observe(duration)
                logger.info(
                    "request completed",
                    extra={
                        "method": request.method,
                        "path": request.url.path,
                        "route": route,
                        "status": status,
                        "duration_ms": round(duration * 1000, 2),
                    },
                )
            request_id_var.reset(token)

    return observability_middleware
