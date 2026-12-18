# Architecture

**Status:** proposed design. Nothing in this document is implemented.

## Goals and boundaries

Second Brain is a multi-tenant knowledge workspace. A **tenant** is a
workspace (personal or shared). Every request, record, file, search query,
realtime connection, background job and AI call belongs to exactly one tenant.

The architecture optimizes for:

- Fast capture and editing with offline tolerance.
- Strong tenant isolation enforced below the UI layer.
- A small number of boring, portable data stores (PostgreSQL and S3 are the
  sources of truth).
- Optional external services (search engine, realtime provider, AI providers)
  that can be absent or swapped without changing the data model.

## System context

```mermaid
flowchart LR
  U[User browser / PWA] -->|HTTPS| WEB[Next.js web app + BFF]
  WEB -->|OIDC session| CLERK[Clerk auth]
  WEB -->|JWT over HTTPS| API[Python API]
  WEB -->|realtime token + sync| RT[Realtime provider: Liveblocks or PartyKit]
  WEB -->|route handlers| AI[Vercel AI SDK streaming]
  API --> PG[(PostgreSQL + pgvector + FTS)]
  API --> S3[(S3 bucket via Silo)]
  API -->|optional projection| SEARCH[(Meilisearch or Typesense)]
  API --> JOBS[Job system: Inngest or Temporal]
  JOBS --> WORKER[Python workers]
  WORKER --> PG
  WORKER --> S3
  WORKER --> SEARCH
  WORKER --> EMB[Embedding / reranker providers]
  AI --> API
  AI --> EMB
  WEB --> OTEL[OpenTelemetry collector]
  API --> OTEL
  WORKER --> OTEL
```

## Components

| Component | Responsibility |
| --- | --- |
| Next.js web app | UI, BlockNote editor, graph view, capture flows, PWA shell. Holds the Clerk session and renders server components. |
| Next.js BFF / route handlers | Same-origin bridge to the Python API; streaming AI endpoints using the Vercel AI SDK; must not access the database directly. |
| Python API | Source of authoritative business logic: authz, tenant checks, documents, search, attachments metadata, realtime token issuance, job scheduling, AI retrieval. |
| Python workers | Embedding, indexing, search projection, file scanning, thumbnails, imports/exports, reminders, tenant purge. |
| PostgreSQL | Source of truth for tenants, users, memberships, documents, versions, links, metadata, chunks/embeddings, audit and outbox. Row-level security. |
| S3 bucket (Silo) | Attachment objects and generated previews, keyed by tenant. |
| Search engine (optional) | Typo-tolerant instant search projection of Postgres data. Never the source of truth. |
| Realtime provider | Yjs document sync, presence and cursors. Persists collaboration updates; snapshots flow back into Postgres. |
| Clerk | Authentication and organization membership. Synced into Postgres as tenant memberships. |
| AI providers | Embeddings, reranking and chat completion behind a provider abstraction. Optional. |
| Job system | Durable scheduling, retries and timers for workers. |
| OpenTelemetry collector | Central traces, metrics and logs with content-redaction rules. |

## Trust boundaries

1. **Browser to Next.js.** Authenticated by Clerk. Client input is untrusted;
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
5. **API to external providers.** Only the minimum content required for the
   feature is sent; see [security-privacy.md](security-privacy.md).

## Primary data flows

### Note read and edit

1. Browser opens a document; Next.js server component fetches it from the
   Python API.
2. For live collaboration, the browser requests a realtime token from the
   Python API, which checks tenant membership and document permission first.
3. Edits travel over Yjs. The realtime provider persists updates.
4. On debounce or disconnect, a snapshot of the document is written back to
   Postgres as a new document version through the API or a signed worker
   callback. Postgres holds the canonical BlockNote JSON.
5. Saving marks search and embedding state stale; an outbox event triggers
   reindexing and optional embedding jobs.

### Quick capture

1. User triggers capture (keyboard shortcut, PWA share target, or button).
2. The client writes locally first (IndexedDB/optimistic state) and queues the
   create request; the UI shows *queued* or *saved* explicitly.
3. The API creates a document in the workspace inbox with the user's default
   capture template.
4. No folder or tag is required. Triage happens later.

### Search

1. Query goes to the Python API (hybrid search endpoint).
2. Baseline: Postgres full-text search with tenant-scoped RLS. If embeddings
   exist, vector candidates come from pgvector and results are fused.
3. Optional reranker reorders the shortlist.
4. If a search engine projection is enabled, it serves instant/prefix queries
   and returns document IDs; the API hydrates results from Postgres.

### AI request

1. Browser calls a Next.js route handler, which streams the answer with the
   Vercel AI SDK.
2. The route handler asks the Python API for tenant-scoped retrieval context
   or delegates the whole tool loop to the API; the chosen split is an open
   decision.
3. Only the requesting tenant's chunks and metadata are retrieved.
4. AI output is a suggestion. Creating or modifying notes requires an
   explicit user action.

### Attachment upload

1. Client requests an upload slot from the API with filename, size and MIME
   type.
2. API validates quota and type, creates a pending attachment row and returns
   a presigned S3 URL under the tenant prefix.
3. Client uploads directly to S3, then confirms; API marks it ready and emits
   an event for scanning, metadata extraction and preview generation.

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
  workers do embedding, indexing, scanning and notifications.
- **The browser never talks to the database or S3 bucket directly** beyond
  short-lived presigned URLs and realtime sessions issued after authorization.
- **AI and search engines are optional.** Core editing, capture and Postgres
  FTS must work when external providers are unconfigured or unavailable.
- **Streaming is for UX, durability is for jobs.** Long or retryable work runs
  in the job system, not in an HTTP request.

## Open decisions affecting architecture

See [open-questions.md](open-questions.md) for the full list: Python web
framework, realtime provider, job system, split of AI orchestration between
Next.js and Python, search engine timing, mobile approach and hosting.
