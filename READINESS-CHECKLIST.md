# Readiness checklist — pending implementation

**Status:** working checklist, 2026-12-23. Everything below is **pending**
(unchecked) at the time of writing. It collects open implementation and
launch-readiness work from [README.md](README.md), [docs/roadmap.md](docs/roadmap.md),
[docs/account-and-billing.md](docs/account-and-billing.md),
[docs/deployment.md](docs/deployment.md),
[docs/security-privacy.md](docs/security-privacy.md),
[docs/observability.md](docs/observability.md),
[docs/testing.md](docs/testing.md), [docs/realtime.md](docs/realtime.md),
[docs/search-and-ai.md](docs/search-and-ai.md),
[docs/post-launch-improvements.md](docs/post-launch-improvements.md) and the
accepted ADRs.

Check an item only when the implementation, tests and documentation are
merged and the verification is recorded. Items already implemented (phases
1–6, account/operator/plan/billing, exports/imports, thumbnails, password
change, object-storage verdict) are intentionally not listed.

## 1. Production launch blockers

### Billing and accounts

- [ ] **Stripe live mode:** provision live API keys and the live webhook
  signing secret, configure the live webhook endpoint, and complete one real
  payment plus cancellation/downgrade test on production. Test mode is
  implemented (ADR 0041); live mode is still pending.
- [ ] **Production auth configuration:** deploy with `AUTH_MODE=local` and
  `APP_ENV=production` (reject dev auth), verify bootstrap operator secret
  rotation and session cookie/TTL settings for production.
- [ ] **Email deliverability:** configure SPF, DKIM and DMARC for the sending
  domain/mailbox and verify verification, reset, invitation and support
  delivery end to end in production.
- [ ] **Plan/rollout rehearsal:** verify plan catalog, quotas and Stripe
  checkout/trial automation; confirm the launch walk-through: sign-up →
  workspace → invite → note → upgrade → downgrade → cancellation → deletion.
- [ ] **Owner launch sign-off** after the readiness checklist is complete.

### Attachments and data safety

- [x] **Attachment virus scanning:** separate ClamAV container scans
  potentially malicious uploads and imports; infected files are deleted
  immediately with uploader feedback, no quarantine; scanner failure fails
  closed. Implemented 2026-12-24 (ADR 0064).
- [ ] **Backup and restore drill:** automate PostgreSQL backups and PITR,
  verify restore on a schedule, cover object-storage backup/versioning and
  tenant purge alignment with bucket versioning, and record final RPO/RTO
  values in an ADR.
- [ ] **Tenant purge verification across all stores:** confirm workspace/
  tenant deletion removes PostgreSQL rows, S3 objects/previews, Meilisearch
  projection, vectors/chunks, realtime state, jobs/outbox and AI data with
  isolation and audit checks.

### Production infrastructure and operations

- [ ] **Production and staging environments:** create separate
  staging/production namespaces and manifests, production S3 bucket and
  lifecycle rules, production ingress/TLS/DNS, and horizontal replicas as
  specified in the proposed production topology.
- [ ] **Secret management:** move production secrets to the chosen
  secret-manager automation, document rotation for DB, S3, realtime, SMTP,
  Stripe, AI credential encryption and operator bootstrap secrets, and
  decide external KMS vs sealed-secret key management.
- [ ] **Observability stack:** deploy the OpenTelemetry collector and a
  telemetry backend, then configure dashboards and alerts for API/DB/outbox/
  jobs/attachments/search/AI/realtime; verify privacy redaction rules and
  record SLOs/RPO/RTO alerts.
- [ ] **Security and privacy launch gates:** publish a security contact and
  private vulnerability-reporting channel, document the incident-response
  procedure, finalize data residency/subprocessor list/legal text in all ten
  languages, and review the over-quota/retention policy before launch.
- [ ] **AI launch defaults:** set tier-specific default budget values
  (Q28 follow-up), verify a live external AI provider end to end (assistant
  chat and attachment summary) with a real user-supplied key, and confirm
  usage ledger, rate limits, prompt-injection and redaction behavior.

### Quality gates

- [ ] **Full accessibility audit:** automated plus manual keyboard/screen
  reader review against WCAG 2.2 AA and the ADHD-friendly checklist.
- [ ] **Automated end-to-end smoke suite:** implement and wire Playwright
  flows (API/UI CRUD, capture, editor, collaboration, attachments, billing,
  settings, admin) and worker/job suites into CI.
- [ ] **Load and performance tests:** run load tests at target concurrency
  for API, realtime rooms, search/graph targets and attachment/object-storage
  flows; verify cost guardrails.
- [ ] **Security and dependency review:** complete the launch security review,
  dependency/vulnerability audit and secret-handling review.
- [ ] **CI documentation checks:** wire the docs link checker (`lychee` or
  equivalent) into CI; keep test counts and documentation status current.

## 2. Hardening and operational follow-ups

These are not listed as launch blockers in the current docs but remain
unimplemented and are the next operational improvements.

- [ ] **Grace-window purge job:** implement automatic removal of soft-deleted
  (trashed) notes after a retention window (allowed by ADR 0004, not
  implemented; trashed notes otherwise remain until manually deleted or the
  workspace is purged).
- [ ] **Attachment/object-storage lifecycle checks:** verify incomplete
  multipart upload cleanup, orphaned pending-upload cleanup, lifecycle rules
  and preview/original deletion on every delete path.
- [ ] **Streaming large I/O:** stream attachment upload/download and ZIP
  export/import instead of buffering whole files in API/BFF memory; increase
  or tune the boto3 connection pool if monitoring shows S3 wait time; use
  previews/resized images in the editor where appropriate (see
  [docs/object-storage-bottleneck.md](docs/object-storage-bottleneck.md)).
- [ ] **AI follow-ups:** apply links/next-steps suggestions where currently
  preview-only; evaluate custom OpenAI-compatible provider endpoints
  (deferred in ADR 0025) and a future local reranker evaluation.
- [ ] **Search/graph benchmarks:** run formal search/graph performance
  benchmarks on a large seeded workspace against the decided targets.
- [ ] **External notifications:** implement email/push notification delivery
  if desired (currently in-app only, deferred from Phase 2).
- [ ] **PWA/mobile polish:** PWA polish and Capacitor native project builds
  only if native capabilities are needed.
- [ ] **Decision follow-ups:** record remaining open decisions (data
  residency, subprocessor finalization, test deployment doc stale auth-mode
  note, attachment deduplication policy) before declaring production ready.

## 3. Documented post-MVP features (not implemented)

- [ ] **Google and Apple sign-in for local accounts** (ADR
  [0052](docs/decisions/0052-google-apple-sign-in.md), Proposed;
  design in
  [docs/post-launch-improvements.md](docs/post-launch-improvements.md#2-google-and-apple-sign-in-for-local-accounts)):
  in-app OIDC authorization-code flow with Google and Apple, provider
  configuration/secrets, `user_identities`/`oauth_states` tables with RLS,
  account-linking rules, Settings sign-in-method management, BFF callback
  routes, ten-language UI/legal updates (including subprocessor/privacy
  text), audit events, tests with fake OIDC providers and live verification.
- [ ] **Daily dashboard with connected social sources and interest
  learning** (design in
  [docs/post-launch-improvements.md](docs/post-launch-improvements.md#1-daily-dashboard-with-connected-social-sources-and-interest-learning)):
  verify official API feasibility for Reddit, Facebook (including groups),
  Threads and Instagram; implement read-only adapters with encrypted OAuth
  tokens and disconnect/deletion callbacks; scheduled ingestion and daily
  dashboard workflows; tenant-scoped `social_connections`, `social_items`,
  `dashboard_snapshots`, `dashboard_feedback`, `ranking_profiles` tables with
  forced RLS; bounded calm UI with Interested/Not-interested feedback,
  explainability and reset; privacy/legal updates and tests.

## 4. Superseded / no longer pending

- Presigned-URL upload/download hardening (ADR 0022) is **not pending**:
  ADR 0058 removed presigned URLs entirely; attachment uploads, downloads,
  previews and inline content go through the API only.
- Hetzner Object Storage scaling was assessed and accepted as not a
  bottleneck at 50–100 users (ADR
  [0063](docs/decisions/0063-object-storage-not-a-bottleneck.md)); revisit
  only if usage approaches the documented thresholds.

## Verification log

- 2026-12-24 — Attachment virus scanning (ADR 0064): ClamAV container
  `secondbrain-clamav` deployed to `secondbrain-test`, API/worker wired via
  `CLAMAV_HOST`, upload/import scanning tests and live EICAR/clean upload
  verification passed.
