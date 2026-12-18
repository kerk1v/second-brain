# 0017 — Deploy self-hosted Temporal in Phase 2

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

ADR [0008](0008-job-system.md) chose Temporal as the job system and deferred
the server. Phase 2 introduces background work: outbox relay, attachment
previews/processing, search indexing jobs and reminders. The owner chose to
run Temporal now, self-hosted in the `secondbrain-test` namespace.

## Options considered

1. Self-hosted Temporal server + worker in `secondbrain-test` now.
2. Temporal Cloud (managed) — needs an account and credentials.
3. Defer Temporal and use a simple outbox worker in Phase 2.

## Decision

Deploy **self-hosted Temporal (open-source server) and the Python worker in
the `secondbrain-test` namespace during Phase 2**:

- Server and UI run in-cluster with PostgreSQL persistence on the cluster
  Postgres (separate database/schema from the application data), on retained
  storage appropriate to the chosen persistence store.
- The Temporal UI is not exposed publicly (internal service or
  authenticated/port-forward access only).
- The Python worker runs as its own Deployment using the same API image or a
  worker target, with the `secondbrain_app` runtime role and tenant-context
  helper for all database work.
- Outbox relay publishes Postgres `outbox_events` to Temporal workflows with
  idempotency keys; workflows/activities follow [jobs.md](../jobs.md).
- No project-owned cloud credentials are required.

## Consequences

- Phase 2 test deployment gains Temporal server, UI, worker and persistence
  workloads; resource requests/limits and storage must fit the cluster.
- Local Compose adds optional Temporal services for development.
- CI tests use fake/in-memory workflow tests and Temporal test environment
  where practical; contract tests against the real server stay opt-in.
- Reminder timers (Phase 2 in-app reminders) can use Temporal durable timers.

## Verification

- Temporal server/worker pods ready in `secondbrain-test`; a test workflow
  runs end to end from an outbox event and records usage/outcome.
- Workflow idempotency, retry and tenant-isolation tests pass.
