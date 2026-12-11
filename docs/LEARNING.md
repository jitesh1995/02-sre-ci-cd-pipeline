# Learning notes

One section per change: what was built, how it works, and what an interviewer
is likely to ask about it.

---

## 2026-12-10: Milestone A1, service foundation

### What was built

The single-file "hello /health" app became a small but real service: an
incident-tracking API with a state machine, Kubernetes-style probes,
Prometheus metrics, JSON logs with request IDs, environment-based config, and
34 unit + integration tests at 100% coverage, all enforced in CI.

### How it works, step by step

1. **Startup.** `uvicorn app.main:app` imports `app/main.py`, which calls
   `create_app()`. The factory reads `Settings` from `APP_*` env vars
   (`app/config.py`), configures logging, creates the repository and a
   Prometheus registry, registers middleware and routers, and returns the app.
2. **Lifespan.** The `lifespan` context manager in `main.py` sets
   `app.state.ready = True` once startup is done and back to `False` on
   shutdown. `/ready` returns 503 until then, so Kubernetes will not send
   traffic to a pod that is still starting or already stopping.
3. **A request arrives.** `observability_middleware` (`app/middleware.py`)
   takes `X-Request-ID` from the caller if it is a short safe token, otherwise
   generates one, and stores it in a `ContextVar`. Every log line written while
   handling this request picks it up automatically in `JsonFormatter`.
4. **Routing and validation.** FastAPI matches the route and validates the
   body against Pydantic models (`app/models.py`). Bad input never reaches
   your code: it gets a 422 automatically.
5. **Business logic.** The route gets the repository through `Depends(get_repository)`
   and calls it. Status changes are checked against `ALLOWED_TRANSITIONS`, a
   dict that *is* the state machine: `open -> acknowledged -> resolved`, with
   `open -> resolved` allowed and `resolved` terminal. Invalid moves raise
   `InvalidTransitionError`, which the route maps to **409 Conflict**.
6. **Response.** After `call_next` returns, the middleware reads the matched
   route template from `request.scope["route"]`, increments
   `http_requests_total{method,route,status}`, records latency in the
   histogram, writes one JSON access log line, and adds `X-Request-ID` to the
   response.
7. **Scrape.** Prometheus calls `/metrics`. `incidents_open` is a gauge with
   `set_function(repository.count_unresolved)`, so it is computed at scrape
   time and can never drift from the data.

### Key lines to look at

- `app/middleware.py` `_route_template`: why metrics use
  `/api/v1/incidents/{incident_id}` and never the real ID.
- `app/models.py` `ALLOWED_TRANSITIONS`: the whole lifecycle in five lines.
- `app/repository.py` `update_status`: check-and-update inside one
  `with self._lock`, so two concurrent PATCHes cannot both pass the check.
- `app/main.py` `lifespan`: readiness tied to the app lifecycle.
- `pyproject.toml`: `--cov-fail-under=90`, `mypy strict`, ruff rule sets
  (including `S` = bandit security checks).
- `tests/conftest.py`: one fresh app per test, so tests are independent.

### Design choices and alternatives

- **App factory vs module-level app.** A factory gives each test its own
  in-memory store and metrics registry. With a global app, metrics from one
  test would leak into the next (Prometheus' default registry is global and
  refuses duplicate metric names).
- **Hand-written middleware vs `prometheus-fastapi-instrumentator`.** The
  library is fine in production; writing ~40 lines yourself shows you
  understand what it does (and the cardinality trap). Either is defensible.
- **stdlib `logging` + JSON formatter vs `structlog`.** Zero extra
  dependencies, and every library that logs via stdlib (uvicorn included) gets
  the same format.
- **In-memory storage.** See [ADR 0001](decisions/0001-in-memory-repository.md):
  keeps CI dependency-free; a `Protocol` keeps the door open for PostgreSQL.
- **Liveness vs readiness.** Liveness never checks dependencies: if the DB is
  down, restarting every pod makes things worse. Dependency checks belong in
  readiness.

### How to run and verify locally

```bash
pip install -r requirements-dev.txt
pytest                                   # 34 tests, coverage report
ruff check . && ruff format --check . && mypy app tests
uvicorn app.main:app
curl -i localhost:8000/ready             # 200 + X-Request-ID header
curl -s -XPOST localhost:8000/api/v1/incidents -H 'content-type: application/json' \
  -d '{"title":"DB failover","severity":"sev1","service":"orders"}'
curl -s localhost:8000/metrics | grep -E 'http_requests_total|incidents_open'
```

### Likely interview questions

1. **"What is the difference between a liveness and a readiness probe, and
   what does each of yours check?"** Liveness answers "should the kubelet
   restart this container?", so `/health` only proves the process responds.
   Readiness answers "should this pod be in the Service's endpoints?", so
   `/ready` returns 503 until the lifespan startup has run and again during
   shutdown. External dependency checks go in readiness only, otherwise an
   outage of the dependency triggers a restart storm.
2. **"Why label metrics by route template rather than URL path?"** Each unique
   label combination is a separate time series held in Prometheus memory.
   `/incidents/<uuid>` would create a new series per incident (unbounded
   cardinality). The template gives one series per endpoint; unknown paths
   (scanners hitting `/wp-admin`) all collapse into `route="unmatched"`.
3. **"How would you find all logs for one failing request across services?"**
   Each request carries `X-Request-ID`: reused from the caller (load balancer
   or upstream service) when present, generated otherwise, stored in a
   `ContextVar` and added to every JSON log line, and echoed in the response.
   Search for that ID in the log backend. The next step up is OpenTelemetry
   trace context (`traceparent`), which does the same thing with spans.
