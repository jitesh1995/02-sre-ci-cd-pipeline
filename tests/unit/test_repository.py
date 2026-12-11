import threading
import uuid

import pytest

from app.models import IncidentCreate, Severity, Status
from app.repository import (
    IncidentNotFoundError,
    InMemoryIncidentRepository,
    InvalidTransitionError,
)


def _new(repo: InMemoryIncidentRepository, title: str = "API latency high") -> uuid.UUID:
    return repo.create(IncidentCreate(title=title, severity=Severity.SEV2, service="checkout")).id


def test_create_starts_open_with_timestamps() -> None:
    repo = InMemoryIncidentRepository()
    incident = repo.get(_new(repo))
    assert incident.status is Status.OPEN
    assert incident.created_at == incident.updated_at


def test_get_unknown_id_raises() -> None:
    with pytest.raises(IncidentNotFoundError):
        InMemoryIncidentRepository().get(uuid.uuid4())


def test_list_is_newest_first_and_filters_by_status() -> None:
    repo = InMemoryIncidentRepository()
    first = _new(repo, "first")
    second = _new(repo, "second")
    repo.update_status(first, Status.RESOLVED)

    assert [i.id for i in repo.list()] == [second, first]
    assert [i.id for i in repo.list(status=Status.OPEN)] == [second]
    assert [i.id for i in repo.list(status=Status.RESOLVED)] == [first]


@pytest.mark.parametrize(
    ("path", "final"),
    [
        ([Status.ACKNOWLEDGED, Status.RESOLVED], Status.RESOLVED),
        ([Status.RESOLVED], Status.RESOLVED),  # skipping acknowledge is allowed
    ],
)
def test_valid_transitions(path: list[Status], final: Status) -> None:
    repo = InMemoryIncidentRepository()
    incident_id = _new(repo)
    for step in path:
        updated = repo.update_status(incident_id, step)
    assert updated.status is final
    assert updated.updated_at > updated.created_at


@pytest.mark.parametrize(
    ("setup", "requested"),
    [
        ([], Status.OPEN),  # no-op transition
        ([Status.ACKNOWLEDGED], Status.OPEN),  # cannot go backwards
        ([Status.RESOLVED], Status.ACKNOWLEDGED),  # resolved is terminal
        ([Status.RESOLVED], Status.OPEN),
    ],
)
def test_invalid_transitions_are_rejected(setup: list[Status], requested: Status) -> None:
    repo = InMemoryIncidentRepository()
    incident_id = _new(repo)
    for step in setup:
        repo.update_status(incident_id, step)
    with pytest.raises(InvalidTransitionError):
        repo.update_status(incident_id, requested)


def test_update_unknown_id_raises() -> None:
    with pytest.raises(IncidentNotFoundError):
        InMemoryIncidentRepository().update_status(uuid.uuid4(), Status.RESOLVED)


def test_count_unresolved() -> None:
    repo = InMemoryIncidentRepository()
    a, _, _ = _new(repo), _new(repo), _new(repo)
    repo.update_status(a, Status.RESOLVED)
    assert repo.count_unresolved() == 2


def test_concurrent_creates_are_all_stored() -> None:
    repo = InMemoryIncidentRepository()
    threads = [threading.Thread(target=_new, args=(repo,)) for _ in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(repo.list()) == 50
