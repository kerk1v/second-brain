# Observability

**Status:** OpenTelemetry bootstrap exists in the API and worker (service name, optional OTLP exporter); a deployed collector/backend and dashboards are not yet configured.

Observability uses **OpenTelemetry** across the Next.js browser and server
code, the Python API and workers, exported through an OpenTelemetry collector
to the chosen backend (vendor open).

## Signals and propagation

- **Traces:** browser page load and user actions → Next.js route/server →
  Python API → database and provider spans; outbox event → job workflow →
  worker spans. Propagate W3C trace context across HTTP, job payloads and
  provider calls.
- **Metrics:** RED (rate, errors, duration) for HTTP endpoints, plus
  subsystem metrics listed below.
- **Logs:** structured JSON with trace/span IDs, severity and service name.
  Correlation to traces is by ID, not by embedding payloads.

## Metrics to emit

| Area | Metrics |
| --- | --- |
| API | request rate, error rate by status class, p50/p95/p99 latency, in-flight requests, rate-limit rejections |
| Auth/tenancy | auth failures, missing membership attempts, RLS context failures (should be zero; alert), workspace switches |
| Database | pool saturation, query latency, slow queries (without content), deadlocks, migration status |
| Editor/save | autosave latency, save failures, conflict rate, offline queue depth, reconnect success |
| Search | FTS latency, vector query latency, hybrid latency, reranker failures, zero-result rate (aggregate only), projection lag/failures |
| AI | request count, latency, tokens in/out/cached/reasoning, estimated cost, provider error rate, rate/budget rejections, aggregate per tenant and provider/model (from `ai_usage` ledger; BYO credentials) |
| Jobs | queue depth, job duration, retries, dead-letter count, outbox lag, reminder delivery delay |
| Attachments | upload success, scan latency/failures, malware detections, preview backlog, storage bytes per tenant |
| Realtime | active rooms, connected clients, snapshot failures, reconnect rate |

## Privacy and redaction rules

Telemetry must never contain:

- Note titles, note content, block text, attachment filenames or bytes.
- Search query text, AI prompts, retrieved chunks or model outputs.
- Emails, names, session tokens, bucket URLs or storage credentials.
- Raw IP addresses in logs without need; if needed for security, hash them.

Allowed attributes:

- `tenant_id` and `user_id` as internal identifiers (restrict access to
  telemetry backend; consider pseudonymized user IDs).
- Document/attachment IDs for tracing internal flows, with access controls.
- HTTP route templates (not raw URLs with IDs where avoidable), status codes,
  provider/model names, reasoning effort labels, token counts and estimated
  cost aggregates (never prompts, responses or credentials).
- Feature flag states.

Redaction is implemented at instrumentation time (no helper that accepts
content exists without explicit naming), and tests assert that sample spans
and logs from a document edit/search/AI call contain none of the seeded note
text.

## Audit log is separate

Security and business actions (role changes, invitations, export, deletion,
attachment malware detection, admin download, AI feature/policy toggle, AI provider credential
add/rotate/delete, AI budget changes) are written to the append-only
`audit_events` table in Postgres, not to telemetry. Telemetry is for
operations and is not a compliance record. Detailed AI usage, tokens and
estimated costs live in the `ai_usage` ledger, not telemetry.

## Sampling, retention and access

- Head sampling for high-volume spans; tail sampling keeps all errors and
  slow traces where the backend supports it.
- Trace and log retention set per environment; production follows the
  privacy policy. Workspace content retention is unlimited (ADR
  [0004](decisions/0004-unlimited-data-retention.md)); telemetry retention
  is operational and never deletes workspace data.
- Telemetry backend access is restricted and audited; dashboards do not show
  content by design.
- Per-tenant operational dashboards use aggregated metrics; support staff
  need an audited path for tenant-specific debugging without exposing note
  content.

## Proposed SLOs and alerts

Targets to confirm in phase 1:

| SLO | Target | Alert |
| --- | --- | --- |
| API availability | 99.9% monthly | Fast burn on 5xx |
| Document read latency | p95 < 300 ms | Sustained breach |
| Save success | p95 < 500 ms, failure < 0.1% | Failure rate and conflict spike |
| Search latency | p95 < 500 ms | Breach, reranker fallback spike |
| Job success | 99% non-retryable-free | Dead-letter > threshold, outbox lag |
| Reminder delivery | p95 within 5 minutes of scheduled time | Delay alert |
| Tenant isolation | zero cross-tenant events | Any violation is a page |
| Attachment scan | p95 < 2 min | Backlog alert |

## Dashboards

- Service overview (web, API, workers) with SLO status.
- Save/editor health, offline queue and conflict rates.
- Search/AI health and per-tenant usage (aggregated).
- Job and outbox health.
- Attachment pipeline.
- Database and vector index health.

## Testing

- Instrumentation unit tests for redaction and attribute allowlists.
- Integration test that traces propagate from API request through outbox to
  worker span.
- Test asserting seeded note content never appears in captured telemetry
  fixtures for edit, search and AI flows.
- Alert rule tests on synthetic metrics where tooling allows.

## Open decisions

- Telemetry backend/vendor (self-hosted vs SaaS) and retention.
- Whether `tenant_id` is stored raw or hashed in telemetry.
- Error tracking vendor (may be covered by the same backend).
- Whether estimated AI cost aggregates appear in per-tenant operational
  dashboards or only in the product usage views.
