# Second Brain

A multi-user, ADHD-friendly personal knowledge management system (PKM):
low-friction capture, a WYSIWYG editor, full-text and local semantic search, a
knowledge graph, real-time collaboration, PARA organisation, and optional
bring-your-own AI over your own notes.

Test deployment: **https://sb-test.kerkhoff.es** (Kubernetes namespace
`secondbrain-test`, Fleet workspace `kerk1v`).

## Status at a glance

| Area | State |
| --- | --- |
| Phase 1 — Foundations (API, web shell, Postgres/RLS, CI, test hosting) | Implemented, deployed to test |
| Phase 2 — Editor, capture, Inbox, attachments, versions, reminders, PWA | Implemented, deployed to test |
| Phase 3 — Realtime collaboration (Yjs/Hocuspocus), presence, snapshots, offline drafts | Implemented, deployed to test |
| Phase 4 — Hybrid search (Meilisearch + FTS + local embeddings), local reranking, graph | Implemented, deployed to test |
| Phase 5 — BYO AI assistant, usage ledger, budgets, rate limits | Implemented, deployed to test |
| Phase 6 — Account layer, members, operator console, plans/quotas, Stripe Billing (test mode), legal pages/cookie consent, support inbox, break-glass, ten languages, onboarding, inline help | Implemented, deployed to test |
| Post-launch features — TipTap editor, wiki links, Trash, four themes, graph polish, cross-space links, resizable images + captions, document summaries, text alignment, local tag suggestions, PARA/CODE workflow, drag-and-drop attachments and inline file cards (ADRs 0031–0046, 0048–0050) | Implemented, deployed to test |
| ADR 0047 — Plan access policies (`admin_only` plans, "Socios ASPATHI" grants) | Implemented, merged to main |
| ADR 0053 — User-owned plans applied across all owned workspaces | Implemented, merged to main |
| Phase 6 hardening and operations | **Partially done** — see [Pending work](#pending-work) |
| Post-launch daily social dashboard | **Not implemented** (design only) |
| Post-launch Google and Apple sign-in (in-app OIDC) | **Not implemented** (documented, post-MVP) |

Detailed phase checklists and exit criteria are in
[docs/roadmap.md](docs/roadmap.md); every accepted decision is listed in
[docs/decisions/README.md](docs/decisions/README.md).

## Features

- **Capture:** global quick capture (Alt+C, PWA share target), Inbox landing,
  optional source URL and target space, offline capture queue, paste/drop
  for images and allowed files, attachments (Silo S3, uploads/downloads via
  the API, 100 MB limit, upload-time thumbnails, ClamAV malware scanning of
  potentially active/binary types with immediate deletion of infected files,
  drag-and-drop panel, inline file cards with file-type icons).
- **Editor:** TipTap 3 (ProseMirror) with headings, marks (including
  highlight), lists/tasks, quotes, code, dividers, text alignment
  (`Mod-Shift-L/E/R`), inline images (resizable, Confluence-style captions),
  inline wiki links with picker and `[[Title]]` input, version history with
  restore, conflict handling, focus mode.
- **Organize:** Spaces with PARA metadata (project/area/resource/archive,
  outcome, status, due date), idempotent localized PARA starter spaces,
  archive/unarchive for notes and spaces (archived spaces can be shown and
  permanently deleted after confirmation), Inbox, tags, local embedding-based
  **Suggest tags** chips, cross-space links/backlinks, knowledge graph, smart
  lists and document filters.
- **Distill:** persistent note summary/key-points field, AI assistant
  summarize/suggest with **Save as note summary**, attachment summaries for
  PDF/text/Markdown/DOCX/PPTX/ODT, local hybrid semantic search with optional
  CPU reranking.
- **Express:** Markdown export per note, workspace export, read-only share
  links with expiry/revocation and a public `/share/[token]` page.
- **Collaboration:** self-hosted Hocuspocus/Yjs server, presence, snapshots
  into versions, offline drafts, single-websocket collaborative client.
- **AI (bring-your-own, optional):** OpenAI, Anthropic, DeepSeek, Google
  Gemini, Mistral and OpenRouter presets; encrypted tenant/personal
  credentials; selectable model and reasoning effort; explicit actions with
  confirmation; token/estimated-cost usage ledger; optional soft/hard budgets
  and per-minute rate limits. Embeddings (`intfloat/multilingual-e5-small`)
  and reranking (`ms-marco-MiniLM-L-6-v2`) are **local CPU only** — no
  external embedding or rerank provider.
- **Accounts and billing:** local email/password accounts (`AUTH_MODE=local`),
  email verification, password recovery via SMTP and in-app password change,
  workspace members and
  invitations, global operator console (`/admin`) with audit log, plan catalog
  with quotas, Stripe Checkout/Customer Portal/webhooks (active in Stripe test
  mode; live keys pending), break-glass read access with reason and expiry,
  support inbox with operator replies, and ZIP export/import of all workspaces,
  notes and attachments into an existing or new workspace.
- **Ten languages:** English, Spanish, German, French, Italian, Portuguese,
  Dutch, Ukrainian, Polish, Russian — UI, help texts and legal pages.
- **Legal and privacy:** imprint, terms with disclaimer, privacy policy, cookie
  policy with consent banner, subprocessor list, localised hover/focus help.
- **ADHD-friendly UX:** capture-first, Inbox, Now (max 3 pins), Focus Mode,
  four selectable themes with **Quiet Rail** as default, quiet hours, gentle
  onboarding, no streaks or shame mechanics.

## Design goals

1. **Capture before organizing** — getting a thought in takes seconds and never
   requires choosing a folder, tag or format first.
2. **Multi-tenant by construction** — every record, file, search entry,
   realtime room, job and AI call is scoped to a workspace and isolated with
   forced row-level security, verified by tests.
3. **ADHD-friendly by default** — low friction, one-thing-at-a-time focus,
   visible state, gentle reminders, no guilt mechanics, keyboard and
   accessibility support ([docs/adhd-friendly.md](docs/adhd-friendly.md)).
4. **Own your data** — notes are portable JSON/Markdown, attachments in
   ordinary object storage, with workspace export and deletion.
5. **AI is optional, local-first for search, bring-your-own for generation** —
   embeddings and reranking run locally on CPU; generative AI is off until a
   provider is configured, is used sparingly, reads only permitted workspace
   data, never writes without confirmation, and logs tokens/cost.

## Technology stack

| Area | Implementation |
| --- | --- |
| Frontend | Next.js (App Router) + TypeScript, Tailwind CSS, shadcn/ui + Radix UI, TanStack Query |
| Editor | TipTap 3 / ProseMirror, content schema v2 (ADR 0031) |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2 async, Alembic migrations |
| Database | PostgreSQL 16 + `pgvector` (JSONB documents, `tsvector` FTS, forced row-level security) |
| Search | Postgres FTS with Meilisearch derived projection; local CPU embeddings `intfloat/multilingual-e5-small`; optional local reranker `ms-marco-MiniLM-L-6-v2` |
| Attachments | S3-compatible Silo bucket (`secondbrain-test` on the test cluster) |
| Realtime | Yjs + self-hosted Hocuspocus server (`services/realtime`) |
| Graph | Cytoscape.js with accessible list fallback |
| AI | Vercel AI SDK (Next.js BFF) with BYO providers: OpenAI, Anthropic, DeepSeek, Google Gemini, Mistral, OpenRouter; local CPU embeddings/reranking; `ai_usage` ledger |
| Auth | Built-in local password accounts (`AUTH_MODE=local`); sessions issued by the API, no external identity provider |
| Jobs | Temporal (self-hosted server + Python worker) |
| Mobile | PWA + Capacitor wrapper |
| Observability | OpenTelemetry bootstrap in API/worker (collector/backend not yet deployed) |

## Repository layout

```text
README.md                      this file
AGENTS.md                      rules for agents and contributors (TDD, commits, tenancy)
LICENSE                        MIT
package.json / pnpm-workspace.yaml / pnpm-lock.yaml
apps/web/                      Next.js app: routes, BFF API routes, components, Vitest tests
services/api/                  FastAPI service: app/, alembic migrations/, pytest tests/
services/realtime/             Hocuspocus/Yjs realtime server (TypeScript, Vitest tests)
docs/                          design docs, ADRs (docs/decisions/), QA references
infra/compose/                 local PostgreSQL + API + web Compose stack
fleet/secondbrain-test/        Fleet/Kustomize bundle for the k3s test namespace
.github/workflows/             CI (api, web, realtime, fleet checks) and image builds
```

## Getting started

Prerequisites: Node 24 + pnpm 10.30, Python 3.12 + `uv`, Docker (for the
Compose stack).

```sh
# Local stack: PostgreSQL 16 + pgvector, API (auto-migrates), web
cd infra/compose && docker compose up --build
# Web http://localhost:3000 · API http://localhost:8000 (OpenAPI at /docs)

# Backend only (needs PostgreSQL + pgvector on 127.0.0.1:5432, see docs/testing.md)
cd services/api && uv sync --frozen && uv run pytest -q

# Web and realtime
pnpm install --frozen-lockfile
pnpm --filter web typecheck && pnpm --filter web lint && pnpm --filter web test && pnpm --filter web build
pnpm --filter realtime typecheck && pnpm --filter realtime test
```

## Testing and CI

- **Backend:** `ruff check app migrations tests` and `pytest -q` in
  `services/api` (currently 175 tests, including RLS/tenant isolation,
  migrations and schema guards).
- **Web:** `tsc --noEmit`, `eslint`, `vitest run` (currently 44 files / 189
  tests) and `next build`.
- **Realtime:** `tsc --noEmit` and Vitest (9 tests, including Yjs round-trips).
- **CI:** `.github/workflows/ci.yml` runs all suites plus Fleet bundle checks;
  `images.yml` builds API, web and realtime images to GHCR on `main`.
- TDD, tenant-isolation and accessibility rules are binding in
  [AGENTS.md](AGENTS.md) and [docs/testing.md](docs/testing.md).

## Deployment

The test deployment runs on k3s via Fleet (`fleet/secondbrain-test/`) including
PostgreSQL/pgvector, Meilisearch, Temporal, the API/worker, web and realtime
services. Images are pinned by digest. Production infrastructure (separate
namespace, secret-manager automation, backups/PITR, OTel backend, Stripe live
mode) is still proposed design — see [docs/deployment.md](docs/deployment.md).

## Documentation

Start with [AGENTS.md](AGENTS.md) for contributor/agent rules. Key docs:

- [docs/architecture.md](docs/architecture.md) — system overview, components, data flows
- [docs/backend.md](docs/backend.md) — Python service structure, API style, persistence
- [docs/data-model.md](docs/data-model.md) — PostgreSQL schema (migrations 0001–0015), JSONB model, embeddings, audit
- [docs/multi-tenancy.md](docs/multi-tenancy.md) — tenants, roles, forced RLS, isolation tests
- [docs/account-and-billing.md](docs/account-and-billing.md) — accounts, members, operator console, plan catalog, Stripe, break-glass, support
- [docs/pricing-cost-model.md](docs/pricing-cost-model.md) — Hetzner + server cost model and 50% gross-margin pricing for Pro/Team
- [docs/object-storage-bottleneck.md](docs/object-storage-bottleneck.md) — Hetzner Object Storage limits and bottleneck assessment at 50/100 users
- [docs/adhd-friendly.md](docs/adhd-friendly.md) — UX principles, accessibility, anti-patterns
- [docs/frontend.md](docs/frontend.md) — Next.js structure, UI kit, mobile strategy
- [docs/editor.md](docs/editor.md) — editor model, images/captions, links, alignment, PARA/CODE fields, Trash
- [docs/graph.md](docs/graph.md) — links, backlinks and knowledge graph
- [docs/search-and-ai.md](docs/search-and-ai.md) — FTS, hybrid search, local embeddings/reranker, BYO AI, usage ledger
- [docs/realtime.md](docs/realtime.md) — Yjs sync, presence, snapshots, offline behaviour
- [docs/attachments.md](docs/attachments.md) — Silo layout, uploads, limits, document summaries
- [docs/silo-setup.md](docs/silo-setup.md) — Silo bucket, access key and secret placement
- [docs/jobs.md](docs/jobs.md) — background work, Temporal workflows, reminders
- [docs/observability.md](docs/observability.md) — OpenTelemetry design and current bootstrap state
- [docs/deployment.md](docs/deployment.md) — runtime topology, environments, configuration
- [docs/security-privacy.md](docs/security-privacy.md) — authn/authz, data protection, AI privacy
- [docs/testing.md](docs/testing.md) — TDD workflow, test layers, isolation and accessibility tests
- [docs/roadmap.md](docs/roadmap.md) — phased delivery with checklists and exit criteria
- [docs/post-launch-improvements.md](docs/post-launch-improvements.md) — daily social dashboard and Google/Apple sign-in (not implemented)
- [docs/open-questions.md](docs/open-questions.md) — decision log and remaining questions
- [docs/decisions/README.md](docs/decisions/README.md) — ADR process and records 0001–0053
- [docs/glossary.md](docs/glossary.md) — shared terminology
- [READINESS-CHECKLIST.md](READINESS-CHECKLIST.md) — pending implementation and production launch checklist

## Pending work

The consolidated pending-implementation and launch-readiness checklist lives in
[READINESS-CHECKLIST.md](READINESS-CHECKLIST.md).

**Phase 6 hardening and operations** (see
[docs/roadmap.md](docs/roadmap.md#phase-6--hardening-mobile-and-operations)):

- Stripe live mode: live keys, live webhook endpoint and one real payment test.
- Backup + restore drill for PostgreSQL and Silo; PITR verification.
- Production infrastructure: separate staging/production namespace,
  secret-manager automation, SPF/DKIM/DMARC.
- OpenTelemetry collector/backend, dashboards and alerts (only the bootstrap exists).
- Presigned-URL hardening is obsolete (ADR 0058 removed presigned URLs);
  attachment virus scanning is implemented in ADR 0064.
- Full accessibility audit and automated end-to-end smoke suite.
- Load, security and dependency review; AI budget/over-quota defaults before paid launch.
- Verify a live external AI provider end-to-end (chat and attachment summary) with a real key.

**Documented, not implemented:**

- [Post-launch](docs/post-launch-improvements.md) — daily dashboard with
  Reddit/Facebook/Threads/Instagram and interest learning; Google and Apple
  sign-in for local accounts (ADR
  [0052](docs/decisions/0052-google-apple-sign-in.md)).

## How decisions are recorded

A statement marked **Proposed** may change. A statement marked **Decided** has
an accepted ADR in `docs/decisions/`. Open choices live in
[docs/open-questions.md](docs/open-questions.md); do not resolve one silently
in code.

## Business model and retention

Second Brain is offered as SaaS with subscription tiers (ADR
[0003](docs/decisions/0003-saas-subscription-tiers.md)). Workspace data is
retained indefinitely while the workspace exists; data volume depends on the
subscription tier and price, and user-initiated deletion still applies (ADR
[0004](docs/decisions/0004-unlimited-data-retention.md)).

## License

MIT. See [LICENSE](LICENSE) and ADR
[0001](docs/decisions/0001-mit-license.md).
