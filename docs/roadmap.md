# Roadmap

**Status:** Phase 1 implementation in progress (approved 2026-12-18).
Phase 2 and later remain design-only until explicitly approved.

Each phase ends with tests green, docs updated and a decision log entry for
any open question it resolves. TDD, tenant isolation and ADHD/accessibility
requirements apply inside every phase, not as a later cleanup.

## Phase 0 — Design and documentation (complete)

Deliverables:

- This documentation set: architecture, data model, multi-tenancy, ADHD UX,
  frontend/editor/graph, search/AI, realtime, attachments, jobs,
  observability, deployment, security, testing and open questions.
- `AGENTS.md` with TDD and commit rules.
- Repository and GitHub project created (public).

Exit criteria:

- User reviews the design and approves moving forward.
- Decisions required for phase 1 are resolved or explicitly deferred with a
  safe default.

## Phase 1 — Foundations (implemented, deployed to test)

Phase-1 decisions recorded in ADRs
[0006](decisions/0006-python-web-framework.md) through
[0012](decisions/0012-client-cache-state.md).

Build the smallest vertical slice with isolation and tests from commit one.

- [x] Monorepo scaffold, tooling, CI, local Compose stack (PostgreSQL + pgvector,
  API and web; local S3 deferred to phase 2 with attachments, optional services
  deferred).
- [x] Python API skeleton: config, health, OpenAPI, structured errors, OTel
  bootstrap (OTLP export optional, self-hosted collector target).
- [x] Clerk integration, webhook sync of users/organizations/memberships into
  Postgres (unit-tested with generated keys; no real Clerk credentials yet, so
  the test deployment uses explicit dev auth).
- [x] Tenant model, roles, tenant-scoped transaction helper, forced RLS policies,
  schema introspection guard and the tenant isolation test suite.
- [x] Minimal Next.js app shell with sign-in and workspace switching.
- [x] Document CRUD without the full editor (create, read, update JSON, delete).
- [x] Decide phase-1 open questions (Q1, Q2, Q3, Q14, Q15, Q17, Q21).

Exit criteria: a user can sign in, switch workspaces, create/read a note via
the API/UI, and the isolation, authorization and migration suites pass in CI.

Status: API and web tests pass locally and in CI (47 backend, 20 web);
public CRUD and cross-tenant denial verified against https://sb-test.kerkhoff.es.
Remaining before calling the phase fully done in production terms: real Clerk
credentials and live webhook verification, Playwright smoke suite, and user
acceptance of the test deployment.

## Phase 2 — Editor, capture and attachments MVP

- BlockNote editor integrated with save states, versions and conflict
  handling for single-user editing.
- Quick capture (keyboard, PWA shortcut/share target) landing in Inbox.
- Now view with pinned notes, resume/recent, Focus Mode shell.
- Spaces/tags basics, wiki links and backlinks extraction.
- Attachment upload/download via presigned S3, quota checks, scanning and
  previews.
- PostgreSQL FTS search with snippets and filters.
- PWA shell, offline capture queue and clear offline states.
- Accessibility baseline: keyboard-first flows, reduced motion, contrast,
  axe tests.

Exit criteria: capture-to-search works end to end for two tenants with
isolation tests, accessibility checks and save-state tests green.

## Phase 3 — Realtime, collaboration and offline editing

- Decide realtime provider (Liveblocks vs PartyKit) via ADR.
- Yjs rooms with tenant/document naming, API-issued short-lived tokens and
  role-aware read-only access.
- Snapshot persistence to Postgres as versions, idempotent and validated.
- Presence and cursors with Focus Mode hiding.
- IndexedDB offline editing and merge on reconnect; queued offline creation.
- Load test at expected concurrency.

Exit criteria: two users edit one note concurrently and offline, merge
correctly, and snapshots persist with isolation and authorization tests.

## Phase 4 — Search depth and graph

- BYO provider configuration (tenant/user), encrypted credential storage,
  provider registry/adapter interface and capability metadata.
- Chunking and opt-in embedding pipeline using a tenant provider, pgvector
  storage and backfill jobs; FTS remains fully functional without them.
- Hybrid retrieval with RRF and optional opt-in reranker, with FTS fallback
  and usage ledger metering.
- Evaluate Meilisearch vs Typesense; enable projection only if justified, with
  tenant-filtered queries and reindex tests.
- Local graph view (react-force-graph or Cytoscape decision), backlinks panel
  and accessible list alternative.
- Search and graph performance tests at target budgets.

Exit criteria: semantic/hybrid search works only when explicitly enabled with
configured credentials, tenant isolation tests pass, provider failure/budget
fallback works cleanly, and graph is navigable without canvas.

## Phase 5 — AI layer (bring-your-own)

- Provider adapters for common providers (OpenAI, Anthropic, DeepSeek, ...)
  with model/reasoning capability metadata and usage metadata.
- Tenant AI settings (owner/admin) and personal AI settings: provider
  credentials, policy, defaults, model and reasoning selection, budgets,
  write-only credential APIs.
- Vercel AI SDK streaming endpoints in the BFF with Python retrieval and
  tenant/user provider resolution; no project-owned AI keys.
- Ask-your-workspace with citations, summaries and preview-only suggestions
  for title/tags/links/next steps; explicit user triggers only, AI disabled
  unless configured and enabled.
- AI usage ledger: tokens, requests, provider/model/reasoning, price catalog
  snapshot and estimated cost; user/workspace usage views.
- Rate limits, soft/hard budgets, prompt-injection safeguards and redaction
  tests proving content/credentials never enter telemetry or logs.

Exit criteria: AI can be disabled or unconfigured without breaking the
product; no project AI credentials exist; every AI call requires configured
user/tenant credentials and explicit action/opt-in; model/reasoning selection
works; usage/cost ledger is complete and tested; write actions require
explicit confirmation; isolation and redaction suites pass.

## Phase 6 — Hardening, mobile and operations

- PWA polish and Capacitor wrapper if native capabilities are needed.
- Full accessibility audit (automated + manual keyboard/screen reader).
- Tenant export and purge workflows verified across all stores.
- Backups, restore drill, SLO dashboards and alerts.
- Load, security and dependency review; cost guardrails verified.
- Subscription tiers, entitlements, quota enforcement and billing provider
  integration ready before public launch (ADRs [0003](decisions/0003-saas-subscription-tiers.md),
  [0004](decisions/0004-unlimited-data-retention.md)); over-quota policy
  documented.
- Privacy policy, subprocessor list and support procedures before public
  onboarding.

Exit criteria: readiness checklist signed off; launch requires explicit user
approval.

## Cross-phase gates

Every phase must keep:

- Tests written first; required suites green in CI.
- Detailed commit per work chunk per [AGENTS.md](../AGENTS.md).
- Sixteen isolation checks: DB, S3, search, vectors, realtime, jobs, AI,
  caches, telemetry.
- ADHD-friendly acceptance checklist for any UI change.
- Documentation updated with status and decisions.
