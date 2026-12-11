# Roadmap: AWS EKS platform (application)

This repo is the application half of a two-repo system: an incident-tracking
API (FastAPI) that runs on the EKS cluster defined in
[`01-devops-aws-eks-terraform`](https://github.com/jitesh1995/01-devops-aws-eks-terraform).

Rules of the road: every change passes `ruff`, `mypy --strict` and `pytest`
(coverage >= 90%) locally and in CI. Nothing here deploys to a real cluster or
uses real AWS credentials.

## Milestone A1: Service foundation (in review)

- [x] Package layout (`app/`, `tests/unit`, `tests/integration`) with an app factory. *Why: testable, one fresh app per test.*
- [x] Incident API under `/api/v1` (create, list with status filter, get, status transitions with 409 on invalid moves). *Why: real endpoints with real rules to test, not just `/health`.*
- [x] Repository abstraction with a thread-safe in-memory store ([ADR 0001](docs/decisions/0001-in-memory-repository.md)). *Why: storage can move to PostgreSQL later without touching routes.*
- [x] `/health` (liveness) and `/ready` (readiness tied to app lifespan). *Why: Kubernetes probes need different semantics.*
- [x] `/metrics` with RED metrics labelled by route template + an `incidents_open` gauge. *Why: Prometheus scraping and bounded label cardinality.*
- [x] Structured JSON logs with a propagated `X-Request-ID`. *Why: searchable logs and per-request tracing.*
- [x] Config via `APP_*` environment variables (pydantic-settings), validated at startup. *Why: twelve-factor config; same image in every environment.*
- [x] ruff + mypy strict + pytest with coverage gate in CI (lint -> test). *Why: quality gates before any image is built.*

## Milestone A2: Container and Helm chart

- [ ] Multi-stage Dockerfile (slim base, non-root user, no build tools in the final image) + `.dockerignore`. *Why: small, safer image.*
- [ ] Graceful shutdown settings (uvicorn timeout, `terminationGracePeriodSeconds`, preStop sleep). *Why: zero dropped requests during rolling updates.*
- [ ] Helm chart: Deployment with liveness/readiness probes, resources, securityContext; Service; HPA (CPU); ServiceAccount annotated for IRSA. *Why: how the app lands on EKS.*
- [ ] `helm lint` + `helm template` + kubeconform in CI. *Why: catch broken manifests before a cluster does.*

## Milestone A3: Delivery pipeline

- [ ] CI stages: lint -> test -> docker build -> trivy image scan (fail on HIGH/CRITICAL) . *Why: shift-left security.*
- [ ] Push-to-ECR job written but gated on an OIDC role being configured (no long-lived keys). *Why: shows the real deploy path without needing credentials.*
- [ ] Image tags from the git SHA; immutable tags in ECR. *Why: every running pod is traceable to a commit.*

## Milestone A4: Observability

- [ ] kube-prometheus-stack values (ServiceMonitor for this app) and a Grafana dashboard (RED panels). *Why: see the metrics this service already exports.*
- [ ] One real alert: 5xx error-rate SLO burn (PrometheusRule) + `docs/runbooks/high-error-rate.md`. *Why: alerts must be actionable and come with a runbook.*

## Milestone A5: One system

- [ ] Mermaid architecture diagram shared with the infrastructure repo; README cross-links; end-to-end flow from `git push` to a running pod.
