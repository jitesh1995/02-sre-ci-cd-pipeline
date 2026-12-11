"""Incident storage.

The API depends on the ``IncidentRepository`` protocol, not on a concrete
store. Today the store is in memory; a PostgreSQL (RDS) implementation can be
added later without touching the routes. See docs/decisions/0001.
"""

import threading
import uuid
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from app.models import ALLOWED_TRANSITIONS, Incident, IncidentCreate, Status


class IncidentNotFoundError(Exception):
    pass


class InvalidTransitionError(Exception):
    def __init__(self, current: Status, requested: Status) -> None:
        super().__init__(f"cannot move incident from '{current}' to '{requested}'")
        self.current = current
        self.requested = requested


class IncidentRepository(Protocol):
    def create(self, data: IncidentCreate) -> Incident: ...
    def get(self, incident_id: UUID) -> Incident: ...
    def list(self, status: Status | None = None) -> list[Incident]: ...
    def update_status(self, incident_id: UUID, status: Status) -> Incident: ...
    def count_unresolved(self) -> int: ...


class InMemoryIncidentRepository:
    """Thread-safe dict-backed store.

    FastAPI runs plain ``def`` endpoints in a thread pool, so two requests can
    touch the dict at once; the lock keeps read-modify-write updates atomic.
    Data is lost on restart and is not shared between replicas, which is fine
    for a demo and called out in the ADR.
    """

    def __init__(self) -> None:
        self._items: dict[UUID, Incident] = {}
        self._lock = threading.Lock()

    def create(self, data: IncidentCreate) -> Incident:
        now = datetime.now(UTC)
        incident = Incident(
            id=uuid.uuid4(),
            title=data.title,
            severity=data.severity,
            service=data.service,
            status=Status.OPEN,
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            self._items[incident.id] = incident
        return incident

    def get(self, incident_id: UUID) -> Incident:
        with self._lock:
            try:
                return self._items[incident_id]
            except KeyError:
                raise IncidentNotFoundError(str(incident_id)) from None

    def list(self, status: Status | None = None) -> list[Incident]:
        with self._lock:
            items = list(self._items.values())
        if status is not None:
            items = [i for i in items if i.status == status]
        return sorted(items, key=lambda i: i.created_at, reverse=True)

    def update_status(self, incident_id: UUID, status: Status) -> Incident:
        with self._lock:
            current = self._items.get(incident_id)
            if current is None:
                raise IncidentNotFoundError(str(incident_id))
            if status not in ALLOWED_TRANSITIONS[current.status]:
                raise InvalidTransitionError(current.status, status)
            updated = current.model_copy(update={"status": status, "updated_at": datetime.now(UTC)})
            self._items[incident_id] = updated
            return updated

    def count_unresolved(self) -> int:
        with self._lock:
            return sum(1 for i in self._items.values() if i.status != Status.RESOLVED)
