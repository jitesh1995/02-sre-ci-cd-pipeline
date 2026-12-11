"""Domain types and API schemas for incidents."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class Severity(StrEnum):
    SEV1 = "sev1"  # customer-facing outage
    SEV2 = "sev2"  # degraded service
    SEV3 = "sev3"  # minor, no customer impact


class Status(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


# The incident lifecycle as data rather than if/else chains, so the rules are
# visible in one place and easy to test. "resolved" is terminal.
ALLOWED_TRANSITIONS: dict[Status, frozenset[Status]] = {
    Status.OPEN: frozenset({Status.ACKNOWLEDGED, Status.RESOLVED}),
    Status.ACKNOWLEDGED: frozenset({Status.RESOLVED}),
    Status.RESOLVED: frozenset(),
}


class IncidentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    severity: Severity
    service: str = Field(min_length=1, max_length=100, description="Affected service")


class StatusUpdate(BaseModel):
    status: Status


class Incident(BaseModel):
    id: UUID
    title: str
    severity: Severity
    service: str
    status: Status
    created_at: datetime
    updated_at: datetime
