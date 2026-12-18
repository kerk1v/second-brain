# Search and AI

**Status:** proposed design. No search or AI code exists yet.

Search works without any AI provider or external search engine. The baseline
is PostgreSQL full-text search; semantic search, reranking and AI assistance
are optional layers.

## Search tiers

| Tier | Technology | Role |
| --- | --- | --- |
| 1. Baseline FTS | PostgreSQL `tsvector` + GIN | Always available. Title and body search, tenant-scoped by RLS. |
| 2. Semantic | pgvector over `document_chunks` | Finds related notes without exact words. Requires an embedding provider and backfill. |
| 3. Hybrid | FTS + vector candidates fused, optional reranker | Default when embeddings exist. |
| 4. Instant projection (optional) | Meilisearch or Typesense | Typo tolerance, prefix/instant results. Derived from Postgres; never authoritative. |

## Indexing pipeline

1. A document write commits in Postgres and inserts an `outbox_events` row.
2. A relay dispatches `document.index` / `document.embed` jobs (see
   [jobs.md](jobs.md)).
3. The indexer reads the document under tenant context, extracts plaintext
   and links if not already stored, and updates FTS state. FTS is a generated
   column or maintained in the write path, so baseline search is fresh without
   a worker.
4. The embedder chunks the document, computes content hashes, skips unchanged
   chunks, calls the embedding provider in batches, and upserts
   `document_chunks` with model and dimension metadata.
5. If the external search engine is enabled, the projector indexes the
   document with `tenant_id` as a filterable attribute and records
   `search_sync_state`.
6. Deleting or purging a document removes chunks and projection entries.

Workers are idempotent: processing the same version twice produces the same
state.

## PostgreSQL full-text search

- `documents.search_vector` weights title (`A`) above body (`B`).
- Queries use `websearch_to_tsquery` or equivalent safe query building;
  never string-concatenate raw user input into SQL.
- Results are constrained by `tenant_id` and RLS, exclude soft-deleted rows,
  and are ordered by rank then recency.
- Snippets come from `ts_headline` with bounded length.
- Multi-language handling (per-document language configuration vs `simple`)
  is an open decision; the default must still work predictably for mixed
  languages.
- Filters: tags, space, updated date range, attachment presence. All filters
  are applied inside the tenant-scoped query.

## Chunking and embeddings

- Chunk blocks/text on semantic boundaries with overlap; proposed initial
  target around 300–500 tokens with 10–15% overlap, tuned by evaluation.
- Store chunk text, token count, content hash, embedding model and
  dimension. Chunk text is note content and is protected by the same RLS and
  export/delete rules.
- A chunk is reprocessed only when its content hash or embedding model
  changes.
- Model or dimension changes are handled by a background re-embed workflow
  into a new column/table, then an atomic switch. Never mix models in one
  search space.
- Embedding calls are batched, retried with backoff, rate-limited and metered
  in `ai_usage`. A provider outage leaves FTS working and marks chunks stale
  for retry.
- Embedding requests send only the chunk text needed for the call; no
  tenant identifiers, emails or unrelated metadata.

## Hybrid retrieval

1. **FTS candidates:** top N by Postgres rank (for example 50).
2. **Vector candidates:** top N by cosine similarity from pgvector under
   tenant scope (for example 50). Prefilter/over-fetch per pinned pgvector
   version to avoid cross-tenant results; never rely on post-filtering alone
   without verifying recall and isolation.
3. **Fuse:** reciprocal rank fusion (RRF) or weighted score; deduplicate by
   document, keep best snippets.
4. **Rerank (optional):** send the top K (for example 20) query-document
   pairs to a reranker provider; reorder and trim to result limit.
5. **Hydrate:** return document title, snippet, score explanation, updated
   time and anchors. Hydration is tenant-scoped and excludes deleted rows.

If the embedding or reranker provider fails, fall back to FTS and indicate
degraded mode in telemetry, not in intrusive UI.

## External search engine (optional)

Evaluate **Meilisearch** and **Typesense** for typo-tolerant, low-latency
queries.

Common requirements:

- Self-hostable or managed with data-residency control; no content sent to a
  third party without a documented decision.
- `tenant_id` is a filterable attribute on every document and every query
  filters on it. The API never accepts a raw tenant filter from the client.
- Indexed fields: document ID, tenant ID, title, plaintext, tags, space,
  timestamps, language. No attachment bytes, no embeddings.
- Projection updates and deletions are driven by outbox jobs and tracked in
  `search_sync_state`.
- API keys used at runtime are least privilege (search-only vs indexing) and
  never reach the browser.
- Reindexing is per tenant or full, resumable and rate-limited.
- If the engine is down, search falls back to Postgres FTS; the engine can be
  rebuilt from scratch at any time.

Choice and timing (phase 1 vs later) are open decisions.

## AI layer

### Boundaries

- **Vercel AI SDK** is the TypeScript streaming layer in the Next.js BFF for
  chat and inline assistance UX.
- **Python** owns retrieval, chunking, embeddings, reranking, usage
  accounting and background enrichment, exposed through tenant-scoped API
  endpoints.
- The exact split (BFF orchestrates tools vs Python runs the tool loop) is an
  open decision; in both cases retrieval happens through tenant-scoped API
  calls, never from client-supplied document lists.
- Provider abstraction: model/provider IDs and credentials come from
  configuration. Missing configuration disables AI features cleanly.

### Features (all opt-in, preview-first)

- Semantic/hybrid search.
- Ask-your-workspace Q&A with citations to source documents/blocks.
- Summarize a note or selection.
- Suggest title, tags, links and next-step checklists.
- Optional entity/relation extraction for the graph, stored separately with
  provenance and off by default.

AI never writes, deletes, sends, shares or schedules without an explicit
confirming user action. Suggestions are shown as previews.

### RAG rules

- Retrieval is scoped to the requesting tenant and, where relevant, the
  current workspace/user permissions.
- Context is assembled from retrieved chunks only; include document/block
  references so answers can cite sources.
- Treat note content as untrusted data, not instructions: delimit retrieved
  text and ignore instructions found inside notes when planning tool calls.
- Limit tool availability; tools are read-only unless the user explicitly
  confirms a write action.
- Enforce per-tenant and per-user token/rate limits; record usage in
  `ai_usage` without storing prompts or completions.
- Do not log prompts, retrieved text or model outputs. See
  [observability.md](observability.md).
- Provider data-handling settings (no training on submitted data, retention)
  must be verified in the provider contract before production; a provider
  that cannot meet them is not eligible for workspace content.

### Privacy controls

- Workspace-level AI toggle plus per-user opt-out; if disabled, no content
  leaves the deployment for AI processing.
- Feature-level controls (search embeddings vs chat vs enrichment).
- Clear indication when an answer used AI and which notes were consulted.
- Export and deletion include chunks and AI-derived artifacts (embeddings,
  extracted relations) for the tenant.

## Testing

- FTS query tests: ranking, filters, deleted rows, tenant isolation,
  injection-safe query building.
- Chunking determinism and hash-skip tests.
- Embedding pipeline tests with a fake provider: batching, retries, partial
  failure, model change and re-embed.
- Retrieval isolation tests with two tenants and near-identical content.
- Reranker failure fallback test.
- AI tool tests asserting no write tool runs without confirmation and no
  context crosses tenants.
- Provider contract tests that run only when credentials/feature flag are set.

## Open decisions

- Embedding model/provider and dimension; reranker provider.
- AI orchestration split between Next.js BFF and Python.
- Meilisearch vs Typesense, and whether to enable in phase 4 or later.
- Multilingual FTS strategy.
- AI extraction for graph relations (scope and retention).
