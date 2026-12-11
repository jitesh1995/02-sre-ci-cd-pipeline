"""Exercise the service over HTTP, the way a client (or the ingress) would."""

import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

NEW_INCIDENT = {"title": "Checkout p99 above 2s", "severity": "sev1", "service": "checkout"}


def test_health_is_always_ok(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_ready_after_startup(client: TestClient) -> None:
    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json()["status"] == "ready"


def test_not_ready_before_startup(app: FastAPI) -> None:
    # Without the context manager the lifespan never runs, which models a pod
    # that is still starting up.
    r = TestClient(app).get("/ready")
    assert r.status_code == 503


def test_incident_lifecycle(client: TestClient) -> None:
    created = client.post("/api/v1/incidents", json=NEW_INCIDENT)
    assert created.status_code == 201
    incident = created.json()
    assert incident["status"] == "open"
    url = f"/api/v1/incidents/{incident['id']}"

    assert client.get(url).json() == incident

    acked = client.patch(url, json={"status": "acknowledged"})
    assert acked.status_code == 200
    assert acked.json()["status"] == "acknowledged"

    resolved = client.patch(url, json={"status": "resolved"})
    assert resolved.json()["status"] == "resolved"

    reopen = client.patch(url, json={"status": "open"})
    assert reopen.status_code == 409
    assert "resolved" in reopen.json()["detail"]


def test_list_filters_by_status(client: TestClient) -> None:
    a = client.post("/api/v1/incidents", json=NEW_INCIDENT).json()
    client.post("/api/v1/incidents", json=NEW_INCIDENT)
    client.patch(f"/api/v1/incidents/{a['id']}", json={"status": "resolved"})

    assert len(client.get("/api/v1/incidents").json()) == 2
    resolved = client.get("/api/v1/incidents", params={"status": "resolved"}).json()
    assert [i["id"] for i in resolved] == [a["id"]]


def test_validation_errors_return_422(client: TestClient) -> None:
    assert (
        client.post("/api/v1/incidents", json={**NEW_INCIDENT, "severity": "sev9"}).status_code
        == 422
    )
    assert client.post("/api/v1/incidents", json={**NEW_INCIDENT, "title": "x"}).status_code == 422
    assert client.get("/api/v1/incidents/not-a-uuid").status_code == 422
    assert client.get("/api/v1/incidents", params={"status": "bogus"}).status_code == 422


def test_unknown_incident_returns_404(client: TestClient) -> None:
    missing = f"/api/v1/incidents/{uuid.uuid4()}"
    assert client.get(missing).status_code == 404
    assert client.patch(missing, json={"status": "resolved"}).status_code == 404


def test_request_id_is_generated_or_propagated(client: TestClient) -> None:
    generated = client.get("/health").headers["X-Request-ID"]
    assert len(generated) == 32
    echoed = client.get("/health", headers={"X-Request-ID": "trace-123"})
    assert echoed.headers["X-Request-ID"] == "trace-123"


def test_unsafe_request_id_is_replaced(client: TestClient) -> None:
    for bad in ["a" * 200, "bad id with spaces", "x\\nfake-log-line"]:
        returned = client.get("/health", headers={"X-Request-ID": bad}).headers["X-Request-ID"]
        assert returned != bad
        assert len(returned) == 32
