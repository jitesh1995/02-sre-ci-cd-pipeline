"""Prometheus metrics for the RED method: Rate, Errors, Duration."""

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram


class Metrics:
    """Owns its own registry so each app instance (and each test) starts clean."""

    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.requests_total = Counter(
            "http_requests_total",
            "HTTP requests handled, by method, route template and status code.",
            ["method", "route", "status"],
            registry=self.registry,
        )
        self.request_duration = Histogram(
            "http_request_duration_seconds",
            "HTTP request latency in seconds, by method and route template.",
            ["method", "route"],
            # Buckets around typical API latencies; the p99 alert threshold
            # (500 ms) sits on a bucket boundary so it can be computed exactly.
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
            registry=self.registry,
        )
        self.incidents_open = Gauge(
            "incidents_open",
            "Incidents that are not yet resolved.",
            registry=self.registry,
        )
