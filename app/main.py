"""Application factory.

``create_app()`` builds a fresh app with its own repository and metrics
registry. Tests call it once per test for isolation; uvicorn uses the
module-level ``app`` below (``uvicorn app.main:app``).
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app import __version__
from app.config import Settings, get_settings
from app.logging_config import configure_logging
from app.metrics import Metrics
from app.middleware import build_observability_middleware
from app.repository import InMemoryIncidentRepository
from app.routes import health, incidents

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json, settings.service_name)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Readiness flips to true only after startup work is done, and back to
        # false on shutdown so Kubernetes stops routing to a terminating pod.
        app.state.ready = True
        logger.info("service started", extra={"environment": settings.environment})
        yield
        app.state.ready = False
        logger.info("service stopping")

    app = FastAPI(title=settings.service_name, version=__version__, lifespan=lifespan)
    app.state.ready = False
    app.state.settings = settings

    repository = InMemoryIncidentRepository()
    app.state.repository = repository

    metrics = Metrics()
    app.state.metrics = metrics
    # Computed at scrape time from the source of truth, so the gauge can never
    # drift from the data.
    metrics.incidents_open.set_function(repository.count_unresolved)

    app.middleware("http")(build_observability_middleware(metrics))
    app.include_router(health.router)
    app.include_router(incidents.router)

    if settings.metrics_enabled:

        @app.get("/metrics", include_in_schema=False)
        def prometheus_metrics() -> Response:
            return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
