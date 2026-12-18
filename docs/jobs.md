# Background jobs

**Status:** Temporal accepted (ADR [0008](decisions/0008-job-system.md)); self-hosted Temporal server + worker in `secondbrain-test` are planned for Phase 2 (ADR [0017](decisions/0017-temporal-self-hosted-phase2.md)). No worker code exists yet.

Durable background work covers indexing, embeddings, attachment processing,
imports/exports, reminders, tenant deletion and maintenance. The job system
is **Temporal** (decided in ADR 0008); Phase 2 deploys it self-hosted in the
test namespace (ADR [0017](decisions/0017-temporal-self-hosted-phase2.md)).

## Options

| Aspect | Temporal | Inngest |
| --- | --- | --- |
| Model | Durable workflows and activities with explicit state, timers and retries | Event-driven functions triggered by events, steps and sleeps |
| Python support | Official Python SDK with mature workflow primitives | Python SDK available; verify feature parity for our needs against pinned version |
| Long-running work | Strong fit for imports, exports, multi-step re-embedding, tenant purge | Step-based functions; verify duration/step limits and self-hosting model |
| Durable timers | Native workflow timers for reminders | Sleep/step scheduling; verify limits |
| Operations | Server + workers to run (cloud or self-hosted) | Cloud or self-hosted; verify operational footprint |
| Next.js integration | Via API/worker services | Native event integration with Next.js |

**Decision (ADR [0008](decisions/0008-job-system.md), deployment in ADR
[0017](decisions/0017-temporal-self-hosted-phase2.md)):** self-hosted Temporal
in the cluster, with the Python worker as a separate Deployment and Postgres
persistence for the Temporal server. The comparison table is kept for history.
The Temporal UI stays internal (not publicly exposed).

## Transactional outbox

Postgres changes and job triggers must not diverge:

1. A request commits its domain change and an `outbox_events` row in the same
   transaction.
2. A relay reads unpublished rows (`FOR UPDATE SKIP LOCKED` or equivalent),
   publishes them to the job system with an idempotency key derived from the
   event ID, then marks `published_at`.
3. Handlers are idempotent: reprocessing the same event or workflow step
   produces the same state (verified with content hashes and unique keys).
4. Failures after commit are retried; the outbox is never dropped before
   publish succeeds. Poison events after max attempts are moved to a dead
   state and surfaced to operators.

Handlers always enter tenant context from the signed payload before touching
the database.

## Job catalogue (proposed)

| Job | Trigger | Tenant scope | Idempotency |
| --- | --- | --- | --- |
| `document.index` | Document saved/deleted | Document's tenant | Document version |
| `document.embed` | Only after explicit workspace opt-in, document saved, or model change | Document's tenant; tenant provider credential only | Chunk hashes + model |
| `search.project` | Document saved/deleted, engine enabled | Document's tenant | Document version + target |
| `attachment.process` | Upload confirmed | Attachment's tenant | Attachment ID + checksum |
| `export.tenant` | Owner/admin request | Requesting tenant | Export ID |
| `purge.tenant` | Delete after grace period | Target tenant (operator-approved workflow) | Tenant ID + attempt |
| `purge.soft_deleted` | Scheduled | Each tenant (or system batch) | Row ID + purge run |
| `reminder.deliver` | Durable timer at user-set time | Reminder's tenant/user | Reminder ID + occurrence |
| `digest.send` | Opt-in schedule | Subscriber's tenant | User + period |
| `reembed.backfill` | Explicit model migration opt-in | One tenant at a time; tenant credential only | Tenant + model + chunk hash |
| `cleanup.expired` | Scheduled | System + per tenant | Key/ID |
| `usage.rollup` | Scheduled | Per tenant | Period |

## Reminders and scheduling

- Reminders store UTC time, user timezone, recurrence rule if any, and
  delivery channels (in-app first; email/push only if configured and opted
  in).
- A durable timer starts the reminder workflow. Editing or deleting the
  reminder cancels or reschedules the timer.
- Quiet hours and per-workspace notification settings are checked at
  delivery time in the user's timezone; reminders during quiet hours are
  deferred according to the user's choice (defer vs deliver silently).
- Delivery is idempotent per occurrence so retries do not duplicate
  notifications.
- No notification contains note content by default.

## Tenant fairness and limits

- Per-tenant concurrency limits so one workspace's bulk import or reindex does
  not starve others.
- Priorities: interactive-related jobs (attachment preview for an open
  document, search sync) above bulk backfills.
- Large tasks (re-embedding, tenant export/purge) are chunked into steps with
  checkpoints and cancellation.
- Quotas and budgets cap AI embedding batches and export frequency; AI jobs
  stop/pause when the tenant budget is exhausted or credential removed.

## Failure handling

- Retries with exponential backoff and jitter; max attempts per job type.
- Non-retryable errors (validation, permission, quota) fail immediately with a
  clear status in `search_sync_state`/attachment status and operator-visible
  logs.
- Dead-letter/failed work is inspectable by operators with tenant context;
  nothing silently disappears.
- Graceful shutdown lets in-flight steps finish or be retried by the job
  system.
- Backpressure: queue depth alerts; rate limits on provider calls.

## Workers

- Separate process/container from the API, same Python codebase and domain
  services, deployed and scaled independently.
- Workers never accept direct user HTTP traffic; internal health and metrics
  only.
- Every handler runs under tenant context and is covered by tenant-isolation
  tests.

## Testing

- Workflow tests with fake time (advance timers without waiting), including
  reminder rescheduling and quiet-hours behavior.
- Idempotency tests that run handlers twice and assert no duplicate effects.
- Outbox relay tests for crash between commit/publish and publish/re-mark.
- Tenant isolation tests for every handler.
- AI jobs do not run without explicit workspace opt-in and a tenant provider
  credential; personal credentials are never used by background jobs; each
  provider call writes an `ai_usage` ledger row.
- Failure injection: provider timeout, attachment scanner failure, partial
  export; assert retry and terminal states.
- Purge tests confirming all stores are cleaned and audit recorded.

## Open decisions

- Email/push providers and notification delivery infrastructure (Phase 2 is
  in-app only, ADR [0019](decisions/0019-notifications-quiet-hours.md)).
- Retention for workflow histories and outbox rows.
- Whether the outbox relay runs as a worker process or job-system workflow.
