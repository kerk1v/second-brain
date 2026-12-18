# Second Brain

A multi-user, ADHD-friendly personal knowledge management system: fast capture,
Notion-style editing, full-text and semantic search, a knowledge graph, and
optional bring-your-own AI assistance over your own notes.

**Status: design phase.** This repository currently contains documentation,
architecture and open decisions only. No application code, database migrations
or infrastructure have been implemented yet. Anything labelled *proposed* is a
design proposal, not a committed implementation.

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
5. **AI is optional, bring-your-own and grounded.** The project ships no AI
   models or provider credentials. AI is disabled until a user or tenant
   configures a common provider (OpenAI, Anthropic, DeepSeek, ...), then model
   and reasoning effort can be selected. AI is used sparingly, only reads the
   requesting workspace's permitted data, never writes without the user's
   confirmation, and every call is tallied with tokens and estimated cost.

## Proposed tech stack

| Area | Choice |
| --- | --- |
| Frontend | Next.js + TypeScript |
| UI kit | shadcn/ui + Tailwind CSS + Radix UI |
| Editor | BlockNote (Notion-style block editor) |
| Primary database | PostgreSQL (JSONB + `tsvector`) |
| Vectors | pgvector |
| Full-text search | Postgres FTS, optionally projected to Meilisearch / Typesense |
| Attachments | S3 (new bucket in the existing Silo deployment) |
| Realtime / sync | Yjs + Liveblocks or PartyKit |
| Graph view | react-force-graph or Cytoscape.js |
| AI layer | Vercel AI SDK + BYO providers (OpenAI, Anthropic, DeepSeek, ...), opt-in embeddings/reranker, usage ledger |
| Auth | Clerk |
| Jobs | Inngest or Temporal |
| Mobile | PWA, then Capacitor; Expo only if justified |
| Observability | OpenTelemetry |
| Backend | Python (FastAPI proposed) |

Several pairs above are deliberate alternatives. They are tracked in
[docs/open-questions.md](docs/open-questions.md) and must be decided before
the phase that needs them.

## Documentation

Start with [AGENTS.md](AGENTS.md) if you are an AI agent or contributor.

- [docs/architecture.md](docs/architecture.md) — system overview, components, data flows, request paths
- [docs/backend.md](docs/backend.md) — Python service structure, API style, persistence rules
- [docs/data-model.md](docs/data-model.md) — PostgreSQL schema, JSONB document model, embeddings, audit
- [docs/multi-tenancy.md](docs/multi-tenancy.md) — tenant model, roles, row-level security, isolation across every subsystem
- [docs/adhd-friendly.md](docs/adhd-friendly.md) — product and UX principles, accessibility, anti-patterns
- [docs/frontend.md](docs/frontend.md) — Next.js app structure, UI kit, mobile strategy
- [docs/editor.md](docs/editor.md) — BlockNote document model, autosave, versioning, collaboration
- [docs/graph.md](docs/graph.md) — links, backlinks and the knowledge graph
- [docs/search-and-ai.md](docs/search-and-ai.md) — FTS, hybrid vector search, reranking, BYO AI providers, model/reasoning selection, usage ledger and boundaries
- [docs/realtime.md](docs/realtime.md) — Yjs sync, presence, provider trade-offs, offline behavior
- [docs/attachments.md](docs/attachments.md) — S3 layout, presigned uploads, quotas, lifecycle
- [docs/jobs.md](docs/jobs.md) — background work, durable workflows, reminders, outbox pattern
- [docs/observability.md](docs/observability.md) — OpenTelemetry traces, metrics, logs, SLOs
- [docs/deployment.md](docs/deployment.md) — proposed runtime topology, environments, configuration
- [docs/security-privacy.md](docs/security-privacy.md) — authn/authz, data protection, export/deletion, AI privacy
- [docs/testing.md](docs/testing.md) — TDD workflow, test layers, tenant-isolation and accessibility tests
- [docs/roadmap.md](docs/roadmap.md) — phased delivery with exit criteria
- [docs/open-questions.md](docs/open-questions.md) — decisions that must be resolved before implementation
- [docs/decisions/README.md](docs/decisions/README.md) — architecture decision record (ADR) process
- [docs/glossary.md](docs/glossary.md) — terms used across the docs

## Current repository layout

```text
README.md          this file
AGENTS.md          rules for agents and contributors
.gitignore         ignores for future frontend/backend work
docs/              design documentation (the only content in phase 0)
  decisions/       ADR process; records are added as decisions are accepted
```

The planned code layout (frontend app, Python API, workers, packages,
infrastructure) is described in [docs/architecture.md](docs/architecture.md).
It is intentionally not created yet.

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
