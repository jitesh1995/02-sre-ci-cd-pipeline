"""Kubernetes probe endpoints.

- ``/health`` (liveness): "is the process alive?" Failing it makes the kubelet
  restart the container, so it must not depend on anything external.
- ``/ready`` (readiness): "should this pod receive traffic?" Failing it only
  removes the pod from the Service endpoints. Once a real database is added,
  its connectivity check belongs here, never in liveness.
"""

from fastapi import APIRouter, Request, Response, status

from app import __version__

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(request: Request, response: Response) -> dict[str, str]:
    if not getattr(request.app.state, "ready", False):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "starting"}
    return {"status": "ready", "version": __version__}
