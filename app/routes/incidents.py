"""Incident API, versioned under /api/v1 so breaking changes can go to /v2."""

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.models import Incident, IncidentCreate, Status, StatusUpdate
from app.repository import (
    IncidentNotFoundError,
    IncidentRepository,
    InvalidTransitionError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/incidents", tags=["incidents"])


def get_repository(request: Request) -> IncidentRepository:
    """Dependency: lets tests swap the store via ``app.dependency_overrides``."""
    repo: IncidentRepository = request.app.state.repository
    return repo


Repo = Annotated[IncidentRepository, Depends(get_repository)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_incident(data: IncidentCreate, repo: Repo) -> Incident:
    incident = repo.create(data)
    logger.info(
        "incident created",
        extra={"incident_id": str(incident.id), "severity": incident.severity},
    )
    return incident


@router.get("")
def list_incidents(
    repo: Repo,
    status_filter: Annotated[Status | None, Query(alias="status")] = None,
) -> list[Incident]:
    """List incidents, newest first; ``?status=open`` filters."""
    return repo.list(status=status_filter)


@router.get("/{incident_id}")
def get_incident(incident_id: UUID, repo: Repo) -> Incident:
    try:
        return repo.get(incident_id)
    except IncidentNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "incident not found") from None


@router.patch("/{incident_id}")
def update_incident_status(incident_id: UUID, body: StatusUpdate, repo: Repo) -> Incident:
    try:
        incident = repo.update_status(incident_id, body.status)
    except IncidentNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "incident not found") from None
    except InvalidTransitionError as exc:
        # 409 Conflict: the request is well-formed but clashes with the
        # resource's current state.
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    logger.info(
        "incident status changed",
        extra={"incident_id": str(incident_id), "status": incident.status},
    )
    return incident
