# Architecture

**Status:** design document; Phases 1–6 and post-launch features are implemented and deployed to the test cluster. Some planned-layout labels below remain historical.

## Goals and boundaries

Second Brain is a multi-tenant knowledge workspace. A **tenant** is a
workspace (personal or shared). Every request, record, file, search query,
realtime connection, background job and AI call belongs to exactly one tenant.

The architecture optimizes for:

- Fast capture and editing with offline tolerance.
- Strong tenant isolation enforced below the UI layer.
- A small number of boring, portable data stores (PostgreSQL and S3 are the
  sources of truth).
- Optional external services (search engine, realtime provider, user/tenant-configured AI providers) that can be absent or swapped without changing the data model.

## System context

```mermaid
flowchart LR
  U[User browser / PWA] -->|HTTPS| WEB[Next.js web app + BFF]
  WEB -->|JWT over HTTPS| API[Python API]
  WEB -->|realtime token + sync| RT[Realtime: self-hosted Hocuspocus/Yjs]
  WEB -->|route handlers| AI[Server-side AI execution: Vercel AI SDK]
  API --> PG[(PostgreSQL + pgvector + FTS)]
  API --> S3[(S3 bucket via Silo)]
  API -->|zINSTREAM scan| CLAMAV[ClamAV scanner container]
  API -->|optional projection| SEARCH[(Meilisearch, Phase 4)]
  API --> JOBS[Job system: Temporal]
  JOBS --> WORKER[Python workers]
  WORKER --> PG
  WORKER --> S3
  WORKER --> SEARCH
  AI --> API
  API -->|BYO credentials + usage| BYO[User/tenant-configured external AI providers: OpenAI, Anthropic, DeepSeek (chat/reasoning, Phase 5)]
  API -->|local query embedding| LOCAL[Local CPU models: multilingual-e5-small embeddings + ms-marco-MiniLM-L-6-v2 rerank (ADR 0029/0030)]
  WORKER -->|opt-in local chunk embeddings; zero cost| LOCAL
  WEB --> OTEL[OpenTelemetry collector]
  API --> OTEL
  WORKER --> OTEL
```

## Components

| Component | Responsibility |
| --- | --- |
| Next.js web app | UI, TipTap (ProseMirror) editor with inline attachment images, graph view, capture flows, PWA shell. Holds the httpOnly session cookie and renders server components. |
| Next.js BFF / route handlers | Same-origin bridge to the Python API; streaming AI endpoints using the Vercel AI SDK; must not access the database directly. Provider credentials are never exposed to the browser; AI calls use user/tenant-configured providers and record usage through the API. |
| Python API | Source of authoritative business logic: authz, tenant checks, documents, search, attachments metadata, realtime token issuance, job scheduling, AI retrieval, local query embeddings (ADR [0029](decisions/0029-local-embeddings-e5-small.md)), BYO provider configuration and AI usage ledger. |
| Python workers | Indexing (non-AI), opt-in local embedding jobs (multilingual-e5-small, CPU), search projection, thumbnails, imports/exports, reminders, tenant purge. |
| ClamAV scanner container | Separate `secondbrain-clamav` Deployment/Service (TCP 3310) scanning potentially malicious attachment uploads/imports via `INSTREAM`; infected files are deleted immediately (ADR [0064](decisions/0064-attachment-virus-scanning.md)). |
| PostgreSQL | Source of truth for tenants, users, memberships, documents, versions, links, metadata, chunks/embeddings, AI provider configs/usage, audit and outbox. Row-level security. |
| S3 bucket (Silo) | Attachment objects and generated previews, keyed by tenant. |
| Search engine (optional) | Typo-tolerant instant search projection of Postgres data. Never the source of truth. |
| Realtime provider | Yjs document sync, presence and cursors. Persists collaboration updates; snapshots flow back into Postgres. |
| Local accounts | Built-in email/password registration, login, verification and password recovery; users, workspaces and memberships are owned by Postgres and issued API session tokens. |
| Local models | CPU-only ONNX models via fastembed/ONNX Runtime: `intfloat/multilingual-e5-small` (384 dims, MIT) for chunk and query embeddings and `ms-marco-MiniLM-L-6-v2` for optional reranking; run in-process by the API and workers. No external calls, no credentials, no per-token cost; weights are cached on a volume (ADR [0029](decisions/0029-local-embeddings-e5-small.md), [0030](decisions/0030-local-reranker-ms-marco-minilm.md)). |
| AI providers | Bring-your-own external providers configured by a tenant admin or user for chat completion/reasoning (Phase 5) through provider adapters. External providers are not used for embeddings or reranking. No project-owned credentials; optional and disabled until configured. |
| Job system | Durable scheduling, retries and timers for workers. |
| OpenTelemetry collector | Central traces, metrics and logs with content-redaction rules. |

## Trust boundaries

1. **Browser to Next.js.** Authenticated by the httpOnly local session cookie. Client input is untrusted;
   tenant and user identity are derived from the session, never from request
   fields.
2. **Next.js to Python API.** Short-lived audience-scoped JWT obtained from
   the authenticated session. The API verifies the token and resolves
   membership again from the database. Internal calls use service
   authentication.
3. **API/workers to PostgreSQL.** Runtime roles are subject to forced RLS and
   cannot bypass it. Migrations use a separate owner role.
4. **API to S3.** Presigned URLs scoped to one object and short TTL; the
   bucket is private.
5. **API/workers to external providers.** Embeddings and reranking never cross
   this boundary: they run locally with multilingual-e5-small and
   ms-marco-MiniLM-L-6-v2 (ADRs [0029](decisions/0029-local-embeddings-e5-small.md),
   [0030](decisions/0030-local-reranker-ms-marco-minilm.md)). Only chat/reasoning
   requests reach external providers, with the minimum content required for the
   feature, a user/tenant-configured credential and an `ai_usage` record; see
   [security-privacy.md](security-privacy.md).

## Primary data flows

### Note read and edit

1. Browser opens a document; Next.js server component fetches it from the
   Python API.
2. For live collaboration, the browser requests a realtime token from the
   Python API, which checks tenant membership and document permission first.
3. Edits travel over Yjs. The realtime provider persists updates.
4. On debounce or disconnect, a snapshot of the document is written back to
   Postgres as a new document version through the API or a signed worker
   callback. Postgres holds the canonical ProseMirror v2 JSON document.
5. Saving marks search state stale; an outbox event triggers reindexing.
   Local embedding jobs run only when the workspace explicitly opted into
   semantic search; they use the local multilingual-e5-small model (ADR
   [0029](decisions/0029-local-embeddings-e5-small.md)) and need no external
   provider credentials. Local embedding/rerank calls and external chat calls
   are both recorded in the usage ledger.

### Quick capture

1. User triggers capture (keyboard shortcut, PWA share target, or button).
2. The client writes locally first (IndexedDB/optimistic state) and queues the
   create request; the UI shows *queued* or *saved* explicitly.
3. The API creates a document in the workspace inbox with the user's default
   capture template.
4. No folder or tag is required. Triage happens later.

### Search

1. Query goes to the Python API (search endpoint).
2. Baseline: Postgres full-text search with tenant-scoped RLS, always available
   and with no AI calls. If semantic search is enabled by the workspace, the
   query is embedded locally with multilingual-e5-small (ADR
   [0029](decisions/0029-local-embeddings-e5-small.md)), vector candidates come
   from pgvector and results are fused.
3. If opt-in reranking is enabled, the local CPU `ms-marco-MiniLM-L-6-v2`
   cross-encoder reorders the top ~20 candidates and records zero-cost local
   usage.
4. If a search engine projection is enabled, it serves instant/prefix queries
   and returns document IDs; the API hydrates results from Postgres.

### AI request

1. A user explicitly triggers an AI action. Without a configured tenant or user
   provider (and workspace permission), no AI request is made; there is no
   project-owned AI key or fallback.
2. The browser calls a Next.js route handler, which streams the answer with
   the Vercel AI SDK. The route handler asks the Python API for tenant-scoped
   retrieval context, provider/model/reasoning resolution and usage recording,
   or delegates the whole call to the API; the chosen split is an open
   decision.
3. Only the requesting tenant's permitted chunks and metadata are retrieved.
4. The server-side AI execution path calls the selected provider with the
   user/tenant credential (never exposed to the browser) and writes an
   `ai_usage` row with tokens and estimated cost.
5. AI output is a suggestion. Creating or modifying notes requires an
   explicit user action. Prompt and response text are never stored in the
   usage ledger.

### Attachment upload

1. Client sends the file bytes to the API (through the Next.js BFF) with the
   filename and optional document id.
2. API validates type, size, quota and document ownership, writes the object
   to the bucket with the server-side storage client and marks the attachment
   ready.
3. An outbox event triggers preview generation; downloads, inline content and
   previews are streamed through API proxy endpoints. The browser never talks
   to object storage directly and receives no presigned URLs (ADR 0058).

## Planned repository layout

Proposed monorepo; directories are created only in implementation phase 1.

```text
apps/
  web/                 Next.js app (TypeScript, App Router)
  mobile/              Capacitor wrapper (later phase; wraps the PWA)
services/
  api/                 Python API (FastAPI proposed)
    migrations/        Alembic migrations
    tests/
  worker/              Python workers and job definitions
    tests/
packages/
  contracts/           Generated API types and shared schemas for TypeScript
infra/
  compose/             Local development stack
  deploy/              Deployment manifests / Helm charts
docs/                  Design documentation (exists now)
```

## Architectural rules

- **Postgres is canonical.** Search engines, vector chunks, realtime snapshots
  and caches are derived and rebuildable per tenant.
- **Tenant scoping is a data-layer guarantee.** See
  [multi-tenancy.md](multi-tenancy.md).
- **No side effects inside a request transaction.** Emit an outbox event;
  workers do embedding, indexing and notifications. Attachment malware
  scanning is an external call to the separate ClamAV container; clean
  uploads become ready in the upload request, infected ones are deleted
  immediately (ADR [0064](decisions/0064-attachment-virus-scanning.md)).
- **The browser never talks to the database or S3 bucket directly**; it uses
  the API (including attachment upload/download proxies) and authorized
  realtime sessions.
- **AI is bring-your-own, optional and sparing.** The project ships no AI
  credentials or embedded models. Core editing, capture and Postgres FTS must
  work when no provider is configured. AI calls require a user/tenant
  provider configuration and explicit action/opt-in; every call is recorded in
  the usage ledger with tokens and estimated price. See
  [search-and-ai.md](search-and-ai.md) and
  [ADR 0005](decisions/0005-byo-ai-usage-ledger.md).
- **Streaming is for UX, durability is for jobs.** Long or retryable work runs
  in the job system, not in an HTTP request.

## Open decisions affecting architecture

See [open-questions.md](open-questions.md) for the full list: realtime provider,
split of AI orchestration between Next.js and Python, search engine timing and
hosting details for later phases.
