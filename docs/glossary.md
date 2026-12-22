# Glossary

- **Tenant / workspace** — an isolated knowledge space. One workspace
  corresponds to one tenant. All data belongs to exactly one tenant.
- **User** — a person with a local account authenticated by email and
  password. A user can be a member of multiple tenants.
- **Membership** — the link between a user and a tenant, with a role
  (`owner`, `admin`, `member`, `viewer`) and status.
- **Primary owner / plan owner** — the earliest active `owner` membership
  of a workspace (ties by user id); that user's `user_billing` plan covers all
  workspaces they primarily own.
- **Tenant context** — the transaction-local setting (`app.tenant_id`) that
  PostgreSQL row-level security uses to filter rows.
- **RLS (row-level security)** — PostgreSQL policies that restrict every query
  to the current tenant. Enabled and forced on all tenant-owned tables.
- **Document / note** — the canonical content entity stored in `documents`,
  with ProseMirror (TipTap) v2 JSON content and derived plaintext.
- **Block** — one unit inside a BlockNote document (paragraph, heading, task,
  callout, wiki link, attachment, AI suggestion and so on) with a stable ID.
- **Space** — optional folder-like grouping of documents. Notes can stay in
  the Inbox without one.
- **Inbox** — the default destination for quick captures, awaiting optional
  triage.
- **Now** — the home view showing a small user-pinned set of documents
  (default max 3) to support one-thing-at-a-time work.
- **Quick capture** — the single-field capture flow available from anywhere
  (keyboard shortcut, share target, home-screen shortcut).
- **Focus Mode** — a reduced-chrome view that hides navigation, badges and
  non-essential interruptions.
- **Chunk** — a bounded piece of document text stored in `document_chunks`
  with an embedding, used for semantic retrieval.
- **Embedding** — a vector representation of a chunk from an embedding model.
  In this project embeddings are computed locally on CPU with
  `intfloat/multilingual-e5-small` (384 dims, ADR 0029); no external provider
  embeddings are used.
- **FTS (full-text search)** — PostgreSQL `tsvector`/GIN search, the always
  available baseline.
- **Hybrid search** — combining FTS and vector candidates, optionally
  reranked.
- **Reranker** — an optional local CPU cross-encoder (`ms-marco-MiniLM-L-6-v2`,
  ADR 0030) that reorders candidate search results by relevance to the query.
  No external reranker providers are used.
- **Yjs / CRDT** — conflict-free replicated data types used for live
  collaboration and offline merging.
- **Presence / awareness** — ephemeral collaborator state (name, cursor) in a
  realtime room; not persisted.
- **Snapshot** — a persisted conversion of a live Yjs document into a stored
  document version.
- **Outbox** — the `outbox_events` table written in the same transaction as a
  domain change, relayed to background jobs.
- **Job / workflow** — durable background work executed by workers
  (Temporal or Inngest).
- **BFF** — backend-for-frontend route handlers in Next.js that bridge the
  browser session to the Python API and stream AI responses.
- **PWA** — installable web app with service worker, offline queue, share
  target and home-screen shortcuts.
- **Capacitor** — wrapper that packages the PWA as a native mobile app when
  native capabilities are needed.
- **pgvector** — PostgreSQL extension storing and indexing embeddings.
- **Meilisearch / Typesense** — optional external search engines used as a
  derived projection for instant/typo-tolerant search.
- **Liveblocks / PartyKit** — candidate realtime providers for Yjs rooms.
- **Temporal / Inngest** — candidate job/workflow systems.
- **AI layer** — local CPU embeddings and reranking for search (no provider
  needed) plus bring-your-own (BYO) external providers configured by
  user/tenant for chat/reasoning only: OpenAI, Anthropic, DeepSeek. Model and
  reasoning effort selectable after configuration; no project AI keys or
  external embedding/rerank accounts.
- **Provider configuration (tenant/user)** — encrypted credential record and
  defaults owned by a tenant (owner/admin managed) or a user (private).
  Workspace-wide background AI uses tenant credentials only.
- **Reasoning effort** — optional per-model setting (none/minimal/low/medium/
  high mapped to provider parameters) selectable when supported; recorded on
  requests and usage.
- **AI usage ledger** — append-only `ai_usage` rows for every provider call:
  tokens (input/output/cached/reasoning), provider/model/reasoning,
  credential scope, price snapshot and estimated cost. No prompt or response
  text.
- **Model price catalog** — operator-maintained versioned per-provider/model
  input/output/cached/reasoning prices used to estimate AI cost; ledger rows
  keep the price snapshot used.
- **AI budget** — optional soft/hard monthly cost cap per user or tenant;
  hard budgets reject AI calls with a clear error.
- **Vercel AI SDK** — TypeScript streaming/AI SDK used in the Next.js BFF
  (bring-your-own provider credentials, never exposed to the browser).
- **SaaS / subscription tier** — hosted product sold in tiers; each tenant
  has a tier that determines data volume limits (and optionally AI quotas).
  See [ADR 0003](decisions/0003-saas-subscription-tiers.md).
- **Over-quota state** — workspace exceeding its tier limits; new writes or
  uploads are rejected until upgraded, without deleting existing data.
- **Quiet hours** — per-user window with default 22:00–08:00 local timezone
  during which notifications are deferred or silent; editable/removable.
- **i18n** — internationalization; Phase 2 ships English and Spanish catalogs.
- **Debounced save** — save after typing pauses (800 ms proposed), flushed on
  blur, route change and pagehide; version snapshots use content-hash dedupe.
- **ADR** — architecture decision record in `docs/decisions/`.
