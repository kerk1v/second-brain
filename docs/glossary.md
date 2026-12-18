# Glossary

- **Tenant / workspace** — an isolated knowledge space. One Clerk Organization
  maps to one tenant. All data belongs to exactly one tenant.
- **User** — a person authenticated via Clerk. A user can be a member of
  multiple tenants.
- **Membership** — the link between a user and a tenant, with a role
  (`owner`, `admin`, `member`, `viewer`) and status.
- **Tenant context** — the transaction-local setting (`app.tenant_id`) that
  PostgreSQL row-level security uses to filter rows.
- **RLS (row-level security)** — PostgreSQL policies that restrict every query
  to the current tenant. Enabled and forced on all tenant-owned tables.
- **Document / note** — the canonical content entity stored in `documents`,
  with BlockNote JSON content and derived plaintext.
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
- **FTS (full-text search)** — PostgreSQL `tsvector`/GIN search, the always
  available baseline.
- **Hybrid search** — combining FTS and vector candidates, optionally
  reranked.
- **Reranker** — an optional model that reorders candidate search results by
  relevance to the query.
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
- **Vercel AI SDK** — TypeScript streaming/AI SDK used in the Next.js BFF.
- **SaaS / subscription tier** — hosted product sold in tiers; each tenant
  has a tier that determines data volume limits (and optionally AI quotas).
  See [ADR 0003](decisions/0003-saas-subscription-tiers.md).
- **Over-quota state** — workspace exceeding its tier limits; new writes or
  uploads are rejected until upgraded, without deleting existing data.
- **ADR** — architecture decision record in `docs/decisions/`.
