# Testing

**Status:** test strategy and implemented suites for Phases 1–6 and the
post-launch features (backend pytest, web Vitest, realtime Vitest; live
verification on the test deployment). The TDD and commit rules in
[AGENTS.md](../AGENTS.md) are binding from the first implementation commit.

## TDD workflow

1. Write a test that describes the behavior and fails for the right reason.
2. Write the smallest implementation that makes it pass.
3. Refactor with tests green.
4. Commit test and implementation together with the detailed commit message
   required by [AGENTS.md](../AGENTS.md).

Bug fixes start with a regression test. Tests assert behavior and boundaries
(including tenant boundaries), not internal implementation details. Do not
mock the database when the behavior depends on PostgreSQL features (RLS,
JSONB, FTS, pgvector); use a real PostgreSQL container.

## Test layers

| Layer | Tooling (proposed) | Scope |
| --- | --- | --- |
| Backend unit | pytest | Domain rules, validators, plaintext/link extractors, chunking, permission matrix, query builders |
| Backend integration | pytest + FastAPI TestClient + Testcontainers PostgreSQL (pgvector) | Repositories, RLS, transactions, migrations, API endpoints, API attachment upload/download flows against local S3 |
| Provider adapters | pytest with fake HTTP servers / stubs | BYO external provider registry/adapters for chat/reasoning (OpenAI, Anthropic, DeepSeek), model/reasoning mapping, usage metadata, realtime, search-engine and job adapters; contract behavior and failure modes. Local embeddings (`multilingual-e5-small`) and reranking (`ms-marco-MiniLM-L-6-v2`) are tested with a deterministic fake runtime; the real fastembed models are verified manually on CPU (ADRs 0029, 0030) |
| Frontend component | Vitest + Testing Library + axe | Components, save-state machine, keyboard interactions, capture, command palette, graph list fallback |
| End-to-end | Playwright | Real browser against web + API + Postgres: sign-in stub/real test org, capture, edit, upload, search, graph navigation, workspace switching, offline/reconnect |
| Workflows/jobs | Job-system test harness with time skipping | Reminder scheduling, retries, idempotency, outbox relay, purge |
| Performance/load | k6 or equivalent | API latency, search latency, realtime rooms, job throughput |
| Docs checks | Markdown link checker | Relative links and anchors remain valid |

External services are replaced with deterministic fakes in the default suite.
Tests requiring real credentials are opt-in and never required for pull
requests.

## Required permanent suites

### Tenant isolation suite

This suite gates every change touching data access, auth, storage, search,
realtime, jobs or AI:

- Seed tenants A and B with users in each. For every endpoint and job handler,
  authenticate as A and try B's IDs (documents, spaces, tags, attachments,
  chunks, graph nodes, reminders, exports) and assert denial or empty result.
- RLS check: for every tenant-owned table, queries without `app.tenant_id`
  return zero rows or fail, and with tenant A context return only A's rows.
- Schema introspection test: any table with `tenant_id` must have RLS enabled
  and forced and a policy; a new tenant-owned table without a policy fails
  CI.
- Missing or forged tenant parameters/headers are ignored or rejected.
- Stale token after membership removal is rejected.
- Composite foreign key attempts across tenants fail.
- Presigned S3 URLs cannot cross tenant prefixes; realtime tokens reject
  cross-tenant rooms; vector neighbors and search results never include
  another tenant; job payloads cannot act on another tenant.
- AI provider configurations and usage ledger are tenant-scoped: personal
  credential rows are inaccessible to tenant admins and other users; tenant
  credentials are inaccessible to unauthorized roles; a user cannot use
  another user's provider configuration.

### Authorization matrix suite

For every role (`owner`, `admin`, `member`, `viewer`) and every capability in
the matrix, a test asserts allowed or denied. Last-owner rules are tested.
Export tests cover member own-content export, member denial of workspace
export, viewer denial of export, writes, reminders and AI (ADR
[0018](decisions/0018-viewer-member-permissions.md)).

### Accessibility and ADHD UX suite

- Axe checks on every page and key dialog with no serious/critical
  violations.
- Keyboard-only capture, edit, save, search and workspace switch flows.
- Focus trap and restore in modals, command palette and slash menu.
- `prefers-reduced-motion` disables animations; high contrast settings apply.
- Save indicator announces state via `aria-live`.
- Graph connections reachable through list view without canvas.
- Performance measurements for the capture path and save state visible within
  budget (automated where practical, otherwise benchmarked per release).

### Save, offline and sync suite

- State machine tests for `editing` → `saving` → `saved`, `offline — queued`,
  `failed — retry`.
- Offline edit then reconnect merges without data loss (Yjs path) or shows a
  resolvable conflict (non-Yjs path).
- Snapshot idempotency, schema validation rejection and version creation.
- Workspace switch never shows cached data from another tenant.

### Data pipeline suite

- FTS ranking/filter/deleted-row behavior and injection-safe query building.
- Chunk hash skip, re-embed on model change, partial provider failure.
- Embedding jobs do not run without explicit workspace opt-in and a tenant
  provider credential; hybrid retrieval falls back to FTS when embeddings or
  reranker are unavailable or budgets are exhausted.
- Search projection sync, reindex and deletion.
- Outbox relay crash windows and handler idempotency.
- Export completeness and tenant purge across Postgres, S3, search, vectors,
  realtime, jobs, AI provider configs and usage ledger (credentials excluded
  from exports, purged on deletion).

### BYO AI and usage suite

This suite gates every change touching AI features, provider configuration or
usage accounting (ADR [0005](decisions/0005-byo-ai-usage-ledger.md)):

- No project-owned AI credentials exist in code, config or fixtures; no AI
  provider call occurs without a configured tenant/user provider and explicit
  user action or feature opt-in.
- Tenant AI configuration requires owner/admin; personal credentials are
  write-only, usable only by their owner, invisible to tenant admins, and
  never returned by any API response. Credential storage is encrypted and
  never appears in logs, exports or telemetry.
- Provider, model and reasoning selection: allowed options resolved from
  provider capabilities and user/tenant policy; precedence (request > user
  default > tenant default) tested; unsupported model/reasoning combinations
  rejected; provider adapters map reasoning settings correctly and parse
  usage metadata.
- Every provider call (chat, suggestion, embedding, rerank, extraction;
  success or failure) writes an `ai_usage` row with provider, model,
  reasoning, feature, credential scope, token counts, price snapshot and
  estimated cost in the catalog currency; prompt/response text is never
  stored.
- Price catalog versioning: historical ledger rows retain their price
  snapshot after catalog updates; missing pricing is handled explicitly
  (for example flagged unpriced).
- Budgets: soft warnings and hard budget enforcement block AI calls with a
  clear error; background embedding jobs pause/stop on budget exhaustion or
  credential removal; personal credentials are never used for tenant
  background jobs.
- Usage visibility: users see own usage; owners/admins see workspace
  aggregate and tenant-credential usage; personal credential usage details
  are not exposed to admins by default.

### Observability redaction suite

Seed notes with unique marker text; exercise edit, search and AI flows; assert
marker text, titles, queries, prompts, provider credentials and bucket URLs
never appear in captured traces, metrics or logs.

### Migration suite

- Upgrade from the previous schema snapshot to head.
- Migration adds tenant-owned tables with RLS and policies in the same
  migration.
- Migration job runs as owner; application role remains non-owner and cannot
  bypass RLS.

## Test data and determinism

- Factories build tenants, users, memberships, documents and attachments with
  fixed seeds; no real user data in fixtures.
- Deterministic clocks and UUID injection for time-sensitive tests.
- No sleeps for timing; use fake timers, job-system time skipping or explicit
  synchronization.
- Tests clean up containers, temp objects and local stores.

## Commands (Phases 1–4)

These commands exist now; Playwright and worker suites arrive in later phases.

| Purpose | Command |
| --- | --- |
| Backend tests | `cd services/api && uv run pytest -q` |
| Backend lint | `cd services/api && uv run ruff check app migrations tests` |
| Frontend unit | `pnpm --filter web test` |
| Typecheck/lint | `pnpm --filter web typecheck && pnpm --filter web lint` |
| Frontend build | `pnpm --filter web build` |
| Realtime tests | `pnpm --filter realtime test` |
| Realtime typecheck/build | `pnpm --filter realtime typecheck && pnpm --filter realtime build` |
| Fleet bundle render | `kubectl kustomize fleet/secondbrain-test > /dev/null` |
| Docs links | `lychee` or equivalent link checker (not yet wired into CI) |

Backend tests expect PostgreSQL 16 with pgvector and an owner role able to
create `secondbrain_app`; override URLs with `TEST_MIGRATION_DATABASE_URL` and
`TEST_DATABASE_URL`. The test session resets the `public` schema and runs
`alembic upgrade head` before the suite.

## CI gates (implemented)

Every push and pull request runs `.github/workflows/ci.yml`:

1. Backend: `uv sync --frozen`, ruff, pytest against `pgvector/pgvector:pg16`
   including schema-guard, RLS/isolation, authorization and webhook tests.
2. Web: `pnpm install --frozen-lockfile`, lint, typecheck, Vitest tests
   (including axe accessibility checks) and production build.
3. Realtime: `pnpm install --frozen-lockfile`, typecheck, Vitest tests and the
   esbuild bundle build. Web tests cover the graph view (mocked Cytoscape),
   AI settings/credential/usage flows and the search mode indicator; backend
   tests use fake provider and Meilisearch HTTP transports (no real keys or
   network calls).
4. Fleet: `kubectl kustomize fleet/secondbrain-test` renders and no plaintext
   `Secret` is committed.

Image builds (`.github/workflows/images.yml`) run on `main` when
`services/api/**`, `services/realtime/**` or `apps/web/**` changes. The end-to-end Playwright smoke
suite is still a proposal for later phases; API/UI CRUD was verified manually
against the test deployment.

Flaky tests are fixed or quarantined with a tracked issue; do not add retries
to hide flakiness. Coverage is a guide, not a substitute for the required
suites; a proposed starting threshold is 80% line coverage on domain/service
modules, excluding generated code.

## Definition of done for a change

- Failing test written first and now passing (or documented reason it is
  docs/infra only).
- Tenant isolation and authorization tests added where relevant.
- Accessibility/ADHD acceptance checklist checked for UI changes.
- Observability added without content leaks.
- AI changes: BYO provider behavior, model/reasoning validation, usage ledger
  and budget checks covered; no project credentials added.
- Docs updated in the same chunk.
- Detailed commit created per [AGENTS.md](../AGENTS.md).
