# 0008 — Job system: Temporal

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Background work (embeddings, attachments, exports, reminders, tenant purge)
needs durable workflows, retries and timers. Open question: Q3.

## Options considered

1. Temporal — durable workflows and activities, native timers, mature Python
   SDK, explicit state and cancellation for long-running per-tenant work.
2. Inngest — event-driven functions with a good Next.js story, but limits and
   self-hosting model need more evaluation for long-running workflows.

## Decision

Use **Temporal** as the job/workflow system. Phase 1 writes the transactional
outbox table and worker structure but does **not** deploy a Temporal server;
workers and the Temporal cluster arrive in the phase that introduces the first
asynchronous jobs. Request handlers remain free of inline long-running work.

## Consequences

- Outbox events are the durable hand-off between Postgres commits and future
  Temporal workflows.
- Temporal deployment (self-hosted or cloud) is a phase 2+ infrastructure task.
- Per-tenant concurrency and idempotency rules from [jobs.md](../jobs.md)
  apply when workflows are added.

## Verification

- Phase 1 tests cover outbox writing rules where present; workflow tests begin
  when Temporal is wired in phase 2.
