# Roadmap

**Status:** Phases 1–5, the Phase 6 account/billing/launch-polish work and
the post-launch editor, attachment and tagging features (ADRs 0033–0046) are
implemented and deployed to the test cluster (2026-12-22). The remaining
Phase 6 hardening and operations items below are still open.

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
- [x] Initial session auth foundation (later replaced by built-in local
  accounts in ADR 0039); the test deployment initially uses explicit dev auth.
- [x] Tenant model, roles, tenant-scoped transaction helper, forced RLS policies,
  schema introspection guard and the tenant isolation test suite.
- [x] Minimal Next.js app shell with sign-in and workspace switching.
- [x] Document CRUD without the full editor (create, read, update JSON, delete).
- [x] Decide phase-1 open questions (Q1, Q2, Q3, Q14, Q15, Q17, Q21).

Exit criteria: a user can sign in, switch workspaces, create/read a note via
the API/UI, and the isolation, authorization and migration suites pass in CI.

Status: API and web tests pass locally and in CI (47 backend, 20 web);
public CRUD and cross-tenant denial verified against https://sb-test.kerkhoff.es.
Remaining before calling the phase fully done in production terms: Playwright
smoke suite and user acceptance of the test deployment.

## Phase 2 — Editor, capture and attachments MVP (implemented, deployed to test)

Decisions recorded in ADRs
[0013](decisions/0013-phase2-scope-mobile-languages.md),
[0014](decisions/0014-version-granularity.md),
[0015](decisions/0015-fts-language-simple.md),
[0016](decisions/0016-attachments-silo-limits-scanning.md),
[0017](decisions/0017-temporal-self-hosted-phase2.md),
[0018](decisions/0018-viewer-member-permissions.md) and
[0019](decisions/0019-notifications-quiet-hours.md). Scope is the full Phase 2
roadmap below; mobile is PWA + Capacitor; UI languages are English and
Spanish; offline is capture-queue only; versioning is debounced save + session
end; FTS uses `simple`; attachments use bucket `secondbrain-test` with no
versioning, 100 MB limit and virus scanning since ADR
[0064](decisions/0064-attachment-virus-scanning.md); Temporal is
self-hosted in `secondbrain-test`; viewers are read-only with no AI and
members can export their own content; notifications are in-app only with
quiet hours default 22:00–08:00.

- BlockNote editor integrated with save states, versions (debounced save +
  session end, hash dedupe) and conflict handling for single-user editing.
- Quick capture (keyboard, PWA shortcut/share target) landing in Inbox,
  including offline capture queue (no offline note editing until Phase 3).
- Now view with pinned notes, resume/recent, Focus Mode shell.
- Spaces/tags basics, wiki links and backlinks extraction.
- Attachment upload/download via presigned S3 (`secondbrain-test` bucket),
  quota checks, 100 MB/allowlist limits, previews; virus scanning in the
  separate ClamAV container since ADR
  [0064](decisions/0064-attachment-virus-scanning.md).
- PostgreSQL FTS search with snippets and filters using the `simple` config.
- PWA shell + Capacitor wrapper; offline capture queue and clear offline states.
- English and Spanish UI with i18n scaffolding.
- Accessibility baseline: keyboard-first flows, reduced motion, contrast,
  axe tests.

Exit criteria: capture-to-search works end to end for two tenants with
isolation tests, accessibility checks and save-state tests green.

Status: implemented and verified on the test deployment (backend 66 tests,
web 34 tests, CI green). Verified live on https://sb-test.kerkhoff.es:
capture/Inbox, FTS search, Silo attachment presign/upload/confirm, preview
generation through Temporal outbox relay + worker, reminder delivery through
Temporal, and workspace export. Remaining caveats: Capacitor native projects
are configured but not built here (no
mobile SDK); the test deployment uses local accounts (ADR 0039).

## Phase 3 — Realtime, collaboration and offline editing (implemented)

Phase 3 decisions: ADRs [0020](decisions/0020-realtime-provider-self-hosted.md)
(self-hosted Yjs server in k3s), [0021](decisions/0021-phase3-collaboration-presence-offline.md)
(all notes live by default; names + cursors presence with Focus Mode hiding;
3–5 s idle + disconnect snapshots with hash dedupe; recent ~20 notes + offline
new notes) and [0022](decisions/0022-s3-hardening-deferred-phase6.md)
(presigned-URL hardening deferred to Phase 6).

- Decide realtime provider: **self-hosted Yjs server in k3s** (ADR 0020).
- Yjs rooms with tenant/document naming, API-issued short-lived tokens and
  role-aware read-only access.
- Snapshot persistence to Postgres as versions, idempotent and validated.
- Presence and cursors with Focus Mode hiding.
- IndexedDB offline editing and merge on reconnect; queued offline creation.
- Load test at expected concurrency.

Exit criteria: two users edit one note concurrently and offline, merge
correctly, and snapshots persist with isolation and authorization tests.

Status: implemented and verified on the test deployment (backend 75 tests,
realtime 9 tests, web 40 tests). The realtime server is the self-hosted
Hocuspocus v4 package in `services/realtime`, deployed as
`secondbrain-realtime` and reachable at `wss://sb-test.kerkhoff.es/realtime`.
Room tokens are minted by the API, read-only for viewers; Yjs state and
BlockNote snapshots are stored in tenant-scoped, RLS-forced tables.
`realtime_document_states` keeps the CRDT state so offline clients merge
without duplicating blocks. Verified live: token issuance, server-side load
seeding, two-client sync, presence propagation and debounced snapshot to
version history. Remaining caveats: a formal load test at target concurrency
has not been run; Playwright offline-browser automation is still absent (the
offline cache/draft behavior is covered by Vitest and the live WebSocket flow
by a manual script); integration tests are not committed.

## Phase 4 — Search depth and graph (implemented)

Phase 4 decisions: ADRs [0023](decisions/0023-phase4-graph-cytoscape-links-capped.md)
through [0028](decisions/0028-phase4-chunking-hybrid-graph-defaults.md), amended
by [0029](decisions/0029-local-embeddings-e5-small.md) and
[0030](decisions/0030-local-reranker-ms-marco-minilm.md): Cytoscape.js graph
with internal links only and local + capped workspace views; self-hosted
Meilisearch projection with Postgres FTS fallback; capability-driven BYO
registry for OpenAI, Anthropic and DeepSeek (chat/reasoning only); **embeddings
are local CPU only with `intfloat/multilingual-e5-small` (384 dims) and
reranking is local CPU only with `ms-marco-MiniLM-L-6-v2`; no external
embedding or rerank providers**; tenant + personal credentials encrypted with
AES-256-GCM for chat providers and owner/admin semantic opt-in; USD price
catalog with optional soft/hard budgets; retrieval and graph defaults.

- BYO provider configuration (tenant/user), AES-256-GCM encrypted credential
  storage (sealed `AI_CREDENTIAL_ENCRYPTION_KEY`), provider registry/adapter
  interface and capability metadata for OpenAI, Anthropic and DeepSeek.
- Chunking (~400 tokens, 10% overlap) and opt-in embedding pipeline using the
  local CPU model `intfloat/multilingual-e5-small` (384 dims, E5 prefixes),
  dimension-aware pgvector storage and backfill jobs; no external provider
  embeddings; FTS remains fully functional without them.
- Hybrid retrieval with RRF (FTS top 50 + vector top 50) and optional opt-in
  local CPU reranker `ms-marco-MiniLM-L-6-v2` (top ~20), with FTS fallback and
  usage ledger metering (local rows zero cost; USD catalog and optional
  soft/hard budgets for external chat providers).
- Deploy Meilisearch self-hosted in `secondbrain-test` as an optional derived
  projection with tenant-filtered queries, outbox sync, search-only keys
  server-side and reindex tests.
- Local graph view (Cytoscape.js), internal-links-only edges, 1–2 hop local
  view plus capped workspace graph, backlinks panel and accessible list
  alternative.
- Search and graph performance tests at target budgets (FTS p95 ≤ 200 ms,
  hybrid API overhead p95 ≤ 500 ms excluding provider time, local graph p95
  ≤ 200 ms).

Exit criteria: semantic/hybrid search works only when explicitly enabled,
with local embeddings and no provider credentials required; tenant isolation
tests pass; reranker failure/budget fallback works cleanly; and graph is
navigable without canvas.

Status: implemented and verified on the test deployment (backend 103 tests,
realtime 9, web 43). Migrations `0004_phase4` and
`0005_phase4_local_models` add the AI credential/settings/usage and
chunk/search-projection tables with forced RLS and rebuild chunk embeddings to
`vector(384)` for local models. BYO provider configuration for chat/reasoning
(OpenAI, Anthropic, DeepSeek), AES-256-GCM credentials, local CPU embeddings
(`intfloat/multilingual-e5-small`) with pgvector chunks and generation-based
re-embedding, hybrid RRF search with local reranking
(`ms-marco-MiniLM-L-6-v2`) and FTS fallback, self-hosted Meilisearch
(`secondbrain-meilisearch`) with tenant-filtered projection/reindex, and the
graph API + Cytoscape view are live. The catalog is
`services/api/app/ai/model_pricing.json` (USD; local models cost zero).
Live checks included provider catalog/credential lifecycle without real keys,
settings validation, user budget, local/workspace graph with a ghost node,
Meilisearch projection via worker workflow (unique-term and typo search
against the public URL), search reindex (8 documents synced), the
authenticated graph page, and local model search on `secondbrain-test`
(multilingual-e5-small embedded 9 documents with 384 dims and zero cost;
hybrid search returned `mode=hybrid`, `degraded=false`, `reranked=true` with
local query-embedding and rerank usage rows). Remaining caveats: external
provider calls were verified with fake HTTP transports and live smoke checks
without real provider keys; no formal search-load benchmark was run; graph
edges are internal links only as decided.

Local-model implementation (ADRs [0029](decisions/0029-local-embeddings-e5-small.md),
[0030](decisions/0030-local-reranker-ms-marco-minilm.md)) is complete: local
embeddings and reranking, dimension-aware `vector(384)` storage with migration
`0005_phase4_local_models`, local model cache volume, registry/settings/UI
simplification and tests. External providers are chat/reasoning only.

Post-Phase-4 note deletion (ADR [0033](decisions/0033-note-delete-trash-restore.md)):
soft delete controls in the Notes/Inbox lists and the editor top action row,
Undo banner after list deletion, member-only Trash API and `/app/{workspace}/trash`
page with Restore and confirmed permanent delete (removes attachments/objects,
derived data and clears incoming link targets). Backend tests: 119; web tests:
69. Automatic grace-window purge remains future work.

Post-Phase-4 graph visuals (ADR [0035](decisions/0035-graph-view-declutter.md)):
labels only by exception with a **Show all labels** toggle, degree-scaled
nodes with a ringed root note and dashed ghosts, theme-aware colours, curved
faded edges with hover neighbourhood highlight, non-animated spaced `cose`
layout for ≤48 nodes and degree `concentric` for denser graphs, unlinked notes
hidden from the workspace canvas until **Show unlinked notes** is on, and a
taller canvas with zoom/fit controls. Web tests: 97.

Post-Phase-4 layout themes (ADR [0034](decisions/0034-four-themes-quiet-rail-default.md)):
the four mockup directions are implemented as real themes — Quiet Rail
(default), Spotlight, Command Deck and Triage Desk — with per-theme shells,
palettes and Now dashboards over real APIs. The choice is saved per user in
workspace preferences (`theme`, default `quiet-rail`) and changed from
Settings → Appearance or the shell Theme select; failed saves revert with an
alert. The `/mockups` gallery remains a static design reference. Backend tests:
119; web tests: 91.

Post-Phase-4 note linking (ADR [0032](decisions/0032-wikilink-nodes-editor-graph.md)):
inline `wikiLink` nodes in the TipTap editor, toolbar note picker with
title-filtered document search, `[[Title]]` input rule, backend sync of nodes
and plaintext to `document_links` (resolved by live id/title, ghosts for
unresolved), graph/backlinks coverage. Backend tests: 115; web tests: 57;
realtime tests: 9.

Cross-space note links (ADR [0043](decisions/0043-cross-space-links.md)):
links are workspace-scoped and may connect notes in different spaces or the
Inbox; the link picker labels results with their space (or Inbox) and offers a
space filter; title resolution prefers the source note's space then the most
recent note; rename propagation does not retarget already-resolved links;
cross-space links appear in local/workspace graphs, backlinks and their space
labels. Backend tests include `tests/test_cross_space_links.py`; web tests
cover the picker filter and backlinks labels.

Post-Phase-4 editor replacement (ADR [0031](decisions/0031-editor-tiptap-images-v2.md)):
BlockNote was replaced by TipTap 3 (ProseMirror) with a WYSIWYG toolbar and
inline attachment images. Content schema is now v2
(`{schema_version: 2, doc: ProseMirror JSON}`); migration
`0007_phase4_editor_v2` converts existing documents, versions, plaintext and
hashes and clears incompatible realtime Yjs states. The realtime server seeds
and snapshots ProseMirror docs via `@tiptap/y-tiptap`; images use
`attachmentId` and the authenticated `/attachments/{id}/content` proxy. Backend
tests: 110; web tests: 53. Verified live on `secondbrain-test`: migration 0007
converted all 11 documents and 25 versions to v2; v2 create/patch with task
lists and an image node round-trips with correct plaintext; image upload
(presign/PUT/confirm) serves via the content proxy as `image/png`; Hocuspocus
seeded a room from the v2 doc, a Yjs edit produced document version 2 with
`source=realtime` and updated plaintext; realtime 9 tests and CI green.

## Phase 5 — AI layer (bring-your-own)

**Implemented and deployed to the test cluster
(ADRs [0036](decisions/0036-phase5-ai-scope-and-orchestration.md) and
[0037](decisions/0037-phase5-ai-implementation.md)).** Next.js BFF streams with the Vercel AI SDK
while Python retrieves cited context via hybrid search, resolves user/tenant
credentials and records usage; providers add Google (Gemini), Mistral and
OpenRouter presets alongside OpenAI, Anthropic and DeepSeek with no custom
base URLs; scope is a full assistant with citations, summaries, suggestions
and confirmed note-edit actions; context is the whole workspace via hybrid
search with citations; budgets stay optional with no default cap (warn 80%,
block 100% when set) plus a 20 requests/minute per-user rate limit; AI
conversations are persisted per user server-side in tenant-scoped RLS tables
included in export and purge. Q26 (provider disclosure/legal wording) is
covered by the assistant disclosure notice and the legal pages (ADR 0042).

- Provider adapters for common providers (OpenAI, Anthropic, DeepSeek, ...)
  for chat/reasoning, with model/reasoning capability metadata and usage
  metadata. External providers are no longer used for embeddings (local
  multilingual-e5-small, ADR 0029) or reranking (local ms-marco-MiniLM-L-6-v2,
  ADR 0030).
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

Status: implemented (backend 132 tests, web 116 tests, realtime 9). The API
adds the six chat/reasoning provider presets with chat pricing, migration
`0008_phase5` (assistant settings columns and RLS-forced `ai_threads`,
`ai_messages`, `ai_pending_actions`, `ai_stream_sessions`), assistant threads
and context preparation using hybrid retrieval with citations, an internal
one-time credential broker guarded by `ASSISTANT_SERVICE_TOKEN`, idempotent
completion with usage ledger rows (reported or estimated tokens), and
confirm/cancel note actions. The Next.js BFF streams with the Vercel AI SDK
for all provider families and finalises usage; `/app/{workspace}/assistant`
provides Ask/Chat/Summarize/Suggest with citations, pending-action previews
and explicit confirmation, and Settings → AI configures the assistant switch,
workspace/user defaults, opt-out and budgets. Export includes threads and
usage metadata. Live provider calls need a user-supplied key; tests use fake
transports. Remaining: links/next-steps are preview-only (not applied), and
optional tier default budgets before launch. Q26 disclosure/legal wording is
covered by the assistant disclosure notice and the legal pages (ADR 0042).


Post-Phase-5 editor, attachments, alignment and tagging:

- Resizable inline images with Confluence-style captions: `widthPercent` and
  `caption` image attributes, drag handle and Small/Medium/Large/Original
  presets, caption input, plaintext caption inclusion and realtime schema
  mirroring (ADR [0044](decisions/0044-resizable-images-captions-document-summaries.md)).
- Document summaries for PDF/text/Markdown/DOCX/PPTX/ODT attachments: local
  extraction, explicit BYO-AI summary action with stored result and
  `attachment_summary` usage ledger rows (ADR 0044).
- Left/center/right text alignment for paragraphs, headings and blockquotes in
  the toolbar with Yjs schema mirroring (ADR [0045](decisions/0045-text-alignment.md)).
- Local existing-tag suggestions using `multilingual-e5-small` tag centroids
  and cached tag-name embeddings, with accept/reject chips in the editor and
  no external AI (ADR [0046](decisions/0046-local-tag-suggestions.md)).
- Launch-polish fixes: NUL/control-character sanitization for PDF summary
  prompts, AI SDK v7 system prompts passed via `instructions`, single
  Hocuspocus websocket lifecycle (prevents duplicated collaborative content),
  and metadata persistence on manual Save.

## Phase 6 — Hardening, mobile and operations

Account-layer implementation (ADRs
[0039](decisions/0039-account-layer-local-auth-implementation.md),
[0040](decisions/0040-operator-plan-catalog-pricing.md),
[0041](decisions/0041-stripe-billing-integration.md)) is implemented; design
and decisions are in [account-and-billing.md](account-and-billing.md) and ADR
[0038](decisions/0038-saas-account-layer.md).

**Account layer:**

- [x] Built-in local accounts (`AUTH_MODE=local`): registration, sign-in,
  e-mail verification, password recovery via SMTP (mailcow), lockout, web
  pages and BFF routes.
- [x] Workspace and member management: Members settings panel and API
  endpoints for listing, invitations (e-mail token), role changes and removal
  with owner/admin rules and last-owner protection.
- [x] Global operator: `is_operator` flag, `/v1/admin` API and `/admin`
  console (tenants, users, usage, plan/override changes, disable/enable,
  audit log); `audit_events`; operator bootstrap from sealed deployment
  secret; audited, reason-bound, time-limited user-targeted break-glass
  content access (ADRs 0042, 0054).
- [x] Plans and entitlements engine: operator-managed plan catalog
  (`plan_catalog`) with limits, monthly and yearly prices, trial days and
  active flag; create/update/delete plans and user plan assignment in the
  `/admin` console; user-level overrides; server-side quota enforcement for
  documents, attachments and members summed across all workspaces owned by
  the user; clear over-quota errors; no data deletion on downgrade (ADRs 0040,
  [0053](decisions/0053-user-owned-plans.md)). The admin workspace list shows
  owner name/email and filters by owner.
- [x] Stripe Billing (ADR 0041): Checkout Sessions from catalog
  monthly/yearly prices, Customer Portal, signed and idempotent
  `/webhooks/stripe` (public `/api/webhooks/stripe` BFF), Settings → Plan and
  billing UI, optional `secondbrain-stripe` secret wiring. Activated in Stripe
  test mode on `secondbrain-test` (restricted test key + webhook signing
  secret sealed); live mode awaits live keys and a live webhook endpoint.
- [x] Legal and support (ADR [0042](decisions/0042-launch-polish-i18n-legal-support.md)):
  imprint, terms with disclaimer, privacy policy, cookie policy with consent
  banner, subprocessor list (mail server, Stripe, hosting, user-chosen AI
  providers) in ten languages; plan descriptions and UI info texts translated;
  user support inbox with operator reply page at `/admin/support`; audited,
  reason-bound, time-limited user-targeted break-glass read access to a
  user's notes across their workspaces; admin workspaces on `/admin/workspaces`;
  first-run onboarding checklist; localised hover/focus help.

**Hardening and operations:**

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

Exit criteria: [READINESS-CHECKLIST.md](../READINESS-CHECKLIST.md) signed off; launch requires explicit user
approval.


### PARA structure and CODE workflow (ADR [0048](decisions/0048-para-code-workflow.md))

Implemented: PARA space kinds/outcome/status/due date and idempotent starter
spaces; non-destructive note and space archive with default exclusion from
lists, search and graph; highlight mark; persistent note summary (editor,
endpoint, assistant save) and source URL; quick-capture source URL and target
space; Markdown export; read-only share links with expiry/revocation and
public `/share/[token]` page; smart-list counts and Notes view filters.

## Implemented: plan access policies (ADR [0047](decisions/0047-admin-plans-and-socios-aspathi.md))

Implemented in migration `0017_plan_access`: plan `access_policy` (`public`,
`admin_only`, `granted`), operator-only non-paid plans, per-user `plan_grants`
designations with expiry/revocation, and the granted plan "Socios ASPATHI"
(`socios-aspathi`) visible/subscribable only to designated users. The admin
console edits policies and grants; the billing panel activates zero-price
granted plans without Stripe.

## Post-launch improvements

Recorded after launch, not part of Phases 1–6 and not implemented. See
[post-launch-improvements.md](post-launch-improvements.md).

- **Daily dashboard with connected social sources and interest learning** —
  finite calm daily digest from the user's Reddit, Facebook (including groups),
  Threads and Instagram accounts; "Interested / Not interested" marks that
  refine future dashboards over time. Source API feasibility (especially
  Facebook groups, Threads and Instagram feeds) must be verified before
  scheduling.
- **Google and Apple registration and sign-in** — in-app OIDC for Google and
  Apple as additional sign-in methods for local accounts, with account
  linking, sign-in-methods management and updated legal/privacy text; design
  and provider setup in
  [post-launch-improvements.md](post-launch-improvements.md#2-google-and-apple-sign-in-for-local-accounts)
  and proposed ADR [0052](decisions/0052-google-apple-sign-in.md).

## Cross-phase gates

Every phase must keep:

- Tests written first; required suites green in CI.
- Detailed commit per work chunk per [AGENTS.md](../AGENTS.md).
- Sixteen isolation checks: DB, S3, search, vectors, realtime, jobs, AI,
  caches, telemetry.
- ADHD-friendly acceptance checklist for any UI change.
- Documentation updated with status and decisions.
