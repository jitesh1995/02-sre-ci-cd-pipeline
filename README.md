# 02-sre-ci-cd-pipeline: incident API

![CI](https://github.com/jitesh1995/02-sre-ci-cd-pipeline/actions/workflows/ci.yml/badge.svg)

A small FastAPI service for tracking operational incidents, built to production
habits: structured logs, Prometheus metrics, Kubernetes-style health probes,
environment-based config, and a strict lint/type/test pipeline.

It is the **application half** of an AWS EKS platform project. The
infrastructure it runs on (VPC, EKS, ECR via Terraform) lives in
[`01-devops-aws-eks-terraform`](https://github.com/jitesh1995/01-devops-aws-eks-terraform).
See [ROADMAP.md](ROADMAP.md) for what is built and what is next, and
[docs/LEARNING.md](docs/LEARNING.md) for a walkthrough of how each part works.

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/incidents` | Open an incident (`title`, `severity`: sev1-3, `service`) |
| `GET` | `/api/v1/incidents?status=open` | List incidents, newest first, optional status filter |
| `GET` | `/api/v1/incidents/{id}` | Fetch one incident |
| `PATCH` | `/api/v1/incidents/{id}` | Change status: `open -> acknowledged -> resolved` (409 on invalid moves) |
| `GET` | `/health` | Liveness probe (process is up) |
| `GET` | `/ready` | Readiness probe (503 until startup completes) |
| `GET` | `/metrics` | Prometheus metrics |

Interactive docs are served at `/docs` (Swagger UI).

## Observability

- **Logs:** one JSON object per line on stdout, each with `request_id`.
  Send `X-Request-ID` to propagate your own ID; the response always echoes it.
- **Metrics:** `http_requests_total{method,route,status}`,
  `http_request_duration_seconds{method,route}` (histogram) and
  `incidents_open`. Routes are labelled by template
  (`/api/v1/incidents/{incident_id}`) to keep label cardinality bounded.

## Configuration

All settings are environment variables with the `APP_` prefix:

| Variable | Default | Meaning |
|---|---|---|
| `APP_SERVICE_NAME` | `incident-api` | Name in logs and OpenAPI title |
| `APP_ENVIRONMENT` | `local` | Free-form environment name, logged at startup |
| `APP_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` (invalid values fail startup) |
| `APP_LOG_JSON` | `true` | `false` for human-readable local logs |
| `APP_METRICS_ENABLED` | `true` | Expose `/metrics` |

## Run locally

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
APP_LOG_JSON=false uvicorn app.main:app --reload
# in another terminal
curl -s -X POST localhost:8000/api/v1/incidents \
  -H 'content-type: application/json' \
  -d '{"title":"Checkout p99 above 2s","severity":"sev1","service":"checkout"}'
curl -s localhost:8000/metrics | grep http_requests_total
```

## Quality checks (same as CI)

```bash
ruff check . && ruff format --check .
mypy app tests
pytest          # unit + integration, fails under 90% coverage
```

## Project layout

```
app/
  main.py            app factory: wiring, lifespan, /metrics
  config.py          APP_* settings
  logging_config.py  JSON log formatter + request-id context
  middleware.py      request id, access log, RED metrics
  metrics.py         Prometheus collectors
  models.py          schemas + incident state machine
  repository.py      storage protocol + in-memory implementation
  routes/            health and incident endpoints
tests/
  unit/              repository, logging, config
  integration/       full HTTP tests incl. metrics and logs
docs/
  decisions/         architecture decision records
  LEARNING.md        explain-it notes per change
```

## Known limitations

Storage is in memory (see [ADR 0001](docs/decisions/0001-in-memory-repository.md)):
data is lost on restart and not shared across replicas. The Dockerfile and Helm
chart arrive in milestone A2.
