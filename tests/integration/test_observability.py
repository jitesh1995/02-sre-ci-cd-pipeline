"""Metrics and access logs are part of the service's contract with operators."""

import json
import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _metric_lines(client: TestClient, name: str) -> list[str]:
    body = client.get("/metrics").text
    return [line for line in body.splitlines() if line.startswith(name)]


def test_metrics_endpoint_uses_prometheus_format(client: TestClient) -> None:
    r = client.get("/metrics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    assert "# TYPE http_requests_total counter" in r.text


def test_requests_are_counted_by_route_template(client: TestClient) -> None:
    for _ in range(3):
        client.get(f"/api/v1/incidents/{uuid.uuid4()}")

    lines = _metric_lines(client, "http_requests_total{")
    # All three IDs collapse into one series: bounded label cardinality.
    expected = (
        'http_requests_total{method="GET",route="/api/v1/incidents/{incident_id}",status="404"} 3.0'
    )
    assert expected in lines
    assert not any("/metrics" in line for line in lines)


def test_unmatched_paths_share_one_label(client: TestClient) -> None:
    client.get("/wp-admin")
    client.get("/.env")
    lines = _metric_lines(client, "http_requests_total{")
    assert 'http_requests_total{method="GET",route="unmatched",status="404"} 2.0' in lines


def test_latency_histogram_is_recorded(client: TestClient) -> None:
    client.get("/health")
    lines = _metric_lines(client, "http_request_duration_seconds_count{")
    assert 'http_request_duration_seconds_count{method="GET",route="/health"} 1.0' in lines


def test_open_incidents_gauge_tracks_data(client: TestClient) -> None:
    body = {"title": "Disk full", "severity": "sev3", "service": "db"}
    first = client.post("/api/v1/incidents", json=body).json()
    client.post("/api/v1/incidents", json=body)
    client.patch(f"/api/v1/incidents/{first['id']}", json={"status": "resolved"})
    assert "incidents_open 1.0" in _metric_lines(client, "incidents_open")


def test_metrics_can_be_disabled() -> None:
    app = create_app(Settings(metrics_enabled=False))
    with TestClient(app) as c:
        assert c.get("/metrics").status_code == 404


def test_access_log_is_json_with_request_id(capsys: pytest.CaptureFixture[str]) -> None:
    # Build the app inside the test so its log handler writes to the stdout
    # that capsys is capturing.
    with TestClient(create_app(Settings(log_json=True))) as client:
        client.get("/health", headers={"X-Request-ID": "trace-xyz"})
    logs = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line]
    access = [entry for entry in logs if entry["message"] == "request completed"]
    assert access, logs
    assert access[-1]["request_id"] == "trace-xyz"
    assert access[-1]["route"] == "/health"
    assert access[-1]["status"] == 200
    assert "duration_ms" in access[-1]
