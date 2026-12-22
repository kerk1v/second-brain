# Second Brain

A multi-user, ADHD-friendly personal knowledge management system: fast capture,
Notion-style editing, full-text and semantic search, a knowledge graph, and
optional bring-your-own AI assistance over your own notes.

**Status: Phases 1–5 implemented; Phase 6 account, billing and launch-polish work implemented.** Phases 1–3 (foundations; editor with version
history, capture/Inbox, Now/Focus Mode, spaces/tags/links/backlinks, Silo
attachments, FTS search, PWA/Capacitor, English/Spanish UI, reminders/quiet
hours, Temporal worker; self-hosted Hocuspocus/Yjs realtime editing with
presence, snapshots and offline editing/drafts) and Phase 4
(capability-driven BYO provider registry for OpenAI, Anthropic and DeepSeek
chat/reasoning providers; AES-256-GCM encrypted tenant/personal credentials;
opt-in semantic indexing with local CPU embeddings `intfloat/multilingual-e5-small`
(384 dims, ADR 0029), pgvector chunks and atomic re-embed generations;
hybrid search with RRF, optional local CPU reranking with `ms-marco-MiniLM-L-6-v2`
(ADR 0030) and usage/budget metering; self-hosted Meilisearch derived
projection with Postgres FTS fallback; Cytoscape.js knowledge graph with
accessible list alternative) are implemented and deployed to
https://sb-test.kerkhoff.es with test-mode sign-in (no Clerk credentials exist
in this environment). External AI providers are optional and used only for
chat/reasoning (Phase 5); embeddings and reranking never call external
providers. The editor is TipTap (ProseMirror) with inline attachment images
and inline note links (`wikiLink` nodes created from a note picker or
`[[Title]]` input rule, synced to the graph) — ADRs 0031 and 0032. Note links
are workspace-scoped and may connect notes across spaces, with the picker
labelling and filtering by space (ADR 0043). Images in the editor are
resizable (drag handle and Small/Medium/Large/Original presets) with a
Confluence-style caption below, paragraphs/headings/blockquotes can be aligned
left, center or right, and document attachments (PDF, text, Markdown,
Office/ODT) can be summarized on request through the configured AI provider
(ADRs 0044 and 0045). Existing workspace tags can be suggested for a note
using local CPU embeddings only, with accept/reject chips and no external AI
(ADR 0046). PARA structure and CODE workflow support (ADR 0048) adds space
kinds/outcome/status/due date and PARA starter spaces, non-destructive note
archive and space archive, highlight marks, persistent note summaries,
source URLs in quick capture and notes, Markdown export, read-only share
links, smart-list filters and assistant summaries saved onto notes. Archived
spaces can be shown in the Spaces panel and permanently deleted after
confirmation (ADR 0049). The
account layer is implemented for local accounts (ADR 0039): email/password
registration, sign-in, verification and password recovery through the
configured SMTP server, workspace member management with e-mail invitations,
a global operator console (`/admin`) with an audit log, and a Free/Pro/Team
plan and quota engine. Stripe subscription billing is integrated (Checkout, Customer Portal, signed
webhooks, Settings → Plan and billing; ADR 0041) and active in Stripe test
mode on the test deployment. Launch polish (ADR 0042) adds ten UI languages
(English, Spanish, German, French, Italian, Portuguese, Dutch, Ukrainian,
Polish, Russian), legal pages (imprint, terms with disclaimer, privacy policy,
cookie policy, subprocessor list) with GDPR cookie consent, a user support
inbox with an operator reply page, audited time-limited break-glass read
access for support/abuse, first-run onboarding, and localised hover help.
Optional Clerk production setup and remaining Phase 6 hardening items are
still open. Notes are
soft-deleted from lists and the editor into a visible Trash with restore,
Undo and confirmed permanent delete (ADR 0033). The four layout directions —
Quiet Rail (default), Spotlight, Command Deck and Triage Desk — are
implemented as selectable workspace themes with palettes, shell chrome and Now
dashboards; the choice is saved per user in workspace preferences (ADR 0034).
The knowledge graph is decluttered with label-by-exception, degree-scaled
nodes, calm layouts, hover highlighting and zoom/fit controls (ADR 0035).
Chat-style AI features (Phase 5) are implemented; remaining Phase 6 hardening
items are listed in [docs/roadmap.md](docs/roadmap.md).

## Design goals

1. **Capture before organizing.** Getting a thought into the system takes
   seconds and never requires choosing a folder, tag or format first.
2. **Multi-tenant by construction.** Every record, file, search index entry,
   realtime room, job and AI call is scoped to a workspace. Isolation is
   enforced in the database and verified by tests, not left to UI filtering.
3. **ADHD-friendly by default.** Low friction, one-thing-at-a-time focus,
   visible state, gentle reminders, no guilt mechanics, and full keyboard and
   accessibility support. Details in [docs/adhd-friendly.md](docs/adhd-friendly.md).
4. **Own your data.** Notes are stored as portable JSON/Markdown with
   attachments in ordinary object storage. Every workspace can export and
   delete its data completely.
5. **AI is optional, local-first for search, bring-your-own for generation.**
   Semantic search and embeddings run locally on CPU with
   multilingual-e5-small, with no provider account, no per-token cost and no
   note content leaving the deployment (ADR 0029). Generative AI is off until
   a user or tenant configures a common external provider (OpenAI, Anthropic,
   DeepSeek, ...); then model and reasoning effort can be selected. AI is used
   sparingly, only reads the requesting workspace's permitted data, never
   writes without the user's confirmation, and every call is tallied with
   tokens and estimated cost.

## Proposed tech stack

| Area | Choice |
| --- | --- |
| Frontend | Next.js + TypeScript |
| UI kit | shadcn/ui + Tailwind CSS + Radix UI |
| Editor | TipTap 3 (ProseMirror) WYSIWYG editor with inline attachment images (ADR 0031) |
| Primary database | PostgreSQL (JSONB + `tsvector`) |
| Vectors | pgvector |
| Full-text search | Postgres FTS, projected to Meilisearch (Phase 4 decision) |
| Attachments | S3 (new bucket in the existing Silo deployment) |
| Realtime / sync | Yjs + self-hosted Hocuspocus server |
| Graph view | Cytoscape.js (Phase 4 decision) |
| AI layer | Local CPU embeddings (`intfloat/multilingual-e5-small`) and reranker (`ms-marco-MiniLM-L-6-v2`), ADR 0029/0030; Vercel AI SDK + BYO external providers (OpenAI, Anthropic, DeepSeek, ...) for chat/reasoning; usage ledger |
| Auth | Clerk |
| Jobs | Temporal |
| Mobile | PWA, then Capacitor; Expo only if justified |
| Observability | OpenTelemetry |
| Backend | Python (FastAPI) |
| Client state | TanStack Query |

Several pairs above are deliberate alternatives. They are tracked in
[docs/open-questions.md](docs/open-questions.md) and must be decided before
the phase that needs them.

## Documentation

Start with [AGENTS.md](AGENTS.md) if you are an AI agent or contributor.

- [docs/architecture.md](docs/architecture.md) — system overview, components, data flows, request paths
- [docs/backend.md](docs/backend.md) — Python service structure, API style, persistence rules
- [docs/data-model.md](docs/data-model.md) — PostgreSQL schema, JSONB document model, embeddings, audit
- [docs/multi-tenancy.md](docs/multi-tenancy.md) — tenant model, roles, row-level security, isolation across every subsystem
- [docs/account-and-billing.md](docs/account-and-billing.md) — designed account layer: Clerk registration/login/password recovery, member management, operator console, Stripe plans and quota enforcement (not implemented)
- [docs/adhd-friendly.md](docs/adhd-friendly.md) — product and UX principles, accessibility, anti-patterns
- [docs/frontend.md](docs/frontend.md) — Next.js app structure, UI kit, mobile strategy
- [docs/editor.md](docs/editor.md) — TipTap/ProseMirror v2 document model, inline images, autosave, versioning, collaboration
- [docs/graph.md](docs/graph.md) — links, backlinks and the knowledge graph
- [docs/search-and-ai.md](docs/search-and-ai.md) — FTS, hybrid vector search, reranking, BYO AI providers, model/reasoning selection, usage ledger and boundaries
- [docs/realtime.md](docs/realtime.md) — Yjs sync, presence, provider trade-offs, offline behavior
- [docs/attachments.md](docs/attachments.md) — S3 layout, presigned uploads, quotas, lifecycle
- [docs/silo-setup.md](docs/silo-setup.md) — Silo bucket, user/access key, policy and secret placement for the test deployment
- [docs/jobs.md](docs/jobs.md) — background work, durable workflows, reminders, outbox pattern
- [docs/observability.md](docs/observability.md) — OpenTelemetry traces, metrics, logs, SLOs
- [docs/deployment.md](docs/deployment.md) — proposed runtime topology, environments, configuration
- [docs/security-privacy.md](docs/security-privacy.md) — authn/authz, data protection, export/deletion, AI privacy
- [docs/testing.md](docs/testing.md) — TDD workflow, test layers, tenant-isolation and accessibility tests
- [docs/roadmap.md](docs/roadmap.md) — phased delivery with exit criteria
- [docs/post-launch-improvements.md](docs/post-launch-improvements.md) — post-launch requirements (daily social dashboard with interest learning)
- [docs/open-questions.md](docs/open-questions.md) — decisions that must be resolved before implementation
- [docs/decisions/README.md](docs/decisions/README.md) — architecture decision record (ADR) process
- [docs/glossary.md](docs/glossary.md) — terms used across the docs

## Quick start

```sh
# Backend (needs PostgreSQL 16 + pgvector on 127.0.0.1:5432, see docs/testing.md)
cd services/api && uv sync --frozen && uv run pytest -q

# Web
pnpm install --frozen-lockfile
pnpm --filter web test && pnpm --filter web typecheck && pnpm --filter web lint

# Local stack (Docker Compose)
cd infra/compose && docker compose up --build
```

Test deployment: https://sb-test.kerkhoff.es (namespace `secondbrain-test`,
Fleet workspace `kerk1v`, see [fleet/secondbrain-test/README.md](fleet/secondbrain-test/README.md)).

## Current repository layout

```text
README.md                      this file
AGENTS.md                      rules for agents and contributors
LICENSE                        MIT
package.json, pnpm-lock.yaml   pnpm workspace
apps/web/                      Next.js app shell, BFF routes, UI components, tests
services/api/                  Python API (FastAPI), Alembic migrations, tests
docs/                          design documentation and ADRs
  decisions/                   accepted architecture decision records
infra/compose/                 local PostgreSQL + API + web Compose stack
fleet/secondbrain-test/        Fleet Kustomize bundle for the k3s test namespace
.github/workflows/             CI (backend, web, fleet validation) and image builds
```

Workers (`services/worker`) are created in the phase that introduces
background jobs; S3, search engine and realtime integrations arrive in
later phases as described in [docs/roadmap.md](docs/roadmap.md).

## How decisions are recorded

A statement marked **Proposed** may change. A statement marked **Decided**
has an accepted ADR in `docs/decisions/`. Open choices are listed in
[docs/open-questions.md](docs/open-questions.md); do not resolve one silently
in code during implementation.

## Business model and retention

Second Brain is offered as SaaS with subscription tiers (ADR
[0003](docs/decisions/0003-saas-subscription-tiers.md)). Workspace data is
retained indefinitely while the workspace exists; data volume depends on the
subscription tier and price, and user-initiated deletion still applies (ADR
[0004](docs/decisions/0004-unlimited-data-retention.md)).

## License

MIT. See [LICENSE](LICENSE) and ADR
[0001](docs/decisions/0001-mit-license.md).
