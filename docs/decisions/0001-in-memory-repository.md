# 0001: In-memory repository behind a protocol

- Status: accepted
- Date: 2026-12-10

## Context

The service needs storage for incidents. The project's goal is to demonstrate
the platform (EKS, CI/CD, observability), not database operations, and CI must
run without any external services or cloud credentials. At the same time the
code should not paint itself into a corner if real persistence is added later.

## Decision

Define an `IncidentRepository` `Protocol` (create / get / list /
update_status / count_unresolved) and implement it with a dict guarded by a
`threading.Lock`. Routes receive the repository through a FastAPI dependency
(`get_repository`), never by importing the concrete class.

## Alternatives considered

- **PostgreSQL (RDS) now.** Realistic, but adds an RDS module, migrations
  (Alembic), secrets handling and a test database container before the
  platform basics exist. Deferred, not rejected.
- **SQLite file.** Persists across restarts locally, but on Kubernetes each
  replica would have its own file, which is misleading; it would need a
  StatefulSet + volume to be honest.
- **Global dict without a lock.** Simpler, but FastAPI runs sync endpoints in a
  thread pool, so concurrent PATCH requests could race on read-modify-write.

## Consequences

- Data is lost on pod restart and is not shared between replicas. With the HPA
  planned in milestone A2, two pods would show different data. That is
  acceptable for a demo and is stated in the README.
- The `incidents_open` gauge is per pod for the same reason.
- Swapping in a database means writing one new class that satisfies the
  protocol and changing one line in `create_app()`; routes and API tests stay
  the same.
