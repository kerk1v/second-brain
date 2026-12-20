# Search and AI

**Status:** Phase 4 implemented and deployed to `secondbrain-test` (ADRs
[0023](decisions/0023-phase4-graph-cytoscape-links-capped.md)–[0028](decisions/0028-phase4-chunking-hybrid-graph-defaults.md)).
Baseline PostgreSQL FTS, opt-in semantic indexing, hybrid retrieval, optional
reranking, the usage ledger/budgets and the optional Meilisearch projection
are live. Implementation specifics are summarized under
[Phase 4 implementation](#phase-4-implementation).

**Amendment (2026-12-20, ADR [0029](decisions/0029-local-embeddings-e5-small.md)):**
embeddings are **local CPU only** using `intfloat/multilingual-e5-small`
(384 dimensions); there are **no external provider embeddings**. The deployed
Phase 4 code still runs the superseded OpenAI embedding path until the
follow-up implementation lands. See
[Local embeddings (ADR 0029)](#local-embeddings-adr-0029).

Search works without any AI provider or external search engine. The baseline
is PostgreSQL full-text search; semantic search uses a local CPU embedding
model (no external provider), while reranking and chat assistance are optional
**bring-your-own-provider** layers (ADR
[0005](decisions/0005-byo-ai-usage-ledger.md)). The project ships no external
AI provider credentials or external embedding accounts.

## Local embeddings (ADR 0029)

- **Model:** `intfloat/multilingual-e5-small` — 384 dimensions, MIT licence,
  ~100 languages including English and Spanish, ~118 MB quantized ONNX.
  CPU-only inference via ONNX Runtime/fastembed in the Python API and worker.
- **No external provider embeddings:** OpenAI, Cohere, Voyage and other
  external providers are not embedding providers. The provider registry,
  credential configuration and UI expose no embedding capability for them.
- **Prefixes:** the adapter sends `query: ` for search queries and `passage: `
  for chunks, as required by the E5 family.
- **Chunks:** ~400 tokens with 10% overlap (ADR 0028), clamped to the model's
  512-token context.
- **Storage:** dimension-aware — the local model uses `vector(384)`; the
  active embedding generation records model and dimension. A model change
  re-runs the generation-based re-embed workflow and swaps atomically.
- **Where it runs:** the API embeds a query in-process; the Temporal worker
  embeds document chunks in batches. Model weights are baked in or cached on
  a persistent volume. No note content leaves the deployment for embedding.
- **Metering:** local calls are recorded in `ai_usage` with provider `local`,
  locally estimated tokens and estimated cost `0`; they do not consume
  provider budgets.
- **Opt-in:** semantic indexing remains owner/admin opt-in per workspace,
  with a backfill notice.
- **External providers' remaining role:** chat/reasoning features (Phase 5)
  and optional cloud reranking only. A local CPU reranker (MiniLM
  cross-encoder, fastembed/FlashRank) is the recommended next addition.
- **Implementation pending:** the deployed Phase 4 code still has the OpenAI
  embedding registry entry, `vector(1536)` chunks and external-credential
  embedding resolution; those are superseded and must be replaced.

## Phase 4 implementation

> **Superseded detail (ADR 0029):** the embedding provider (OpenAI), the
> fixed `vector(1536)` embedding storage and external-credential embedding
> resolution described below are being replaced by local CPU
> `intfloat/multilingual-e5-small` embeddings (384 dims) and dimension-aware
> storage. Everything else in this section (providers for chat/reason,
> credentials, budgets, hybrid fusion, reranker, Meilisearch projection)
> remains valid. The deployment on `secondbrain-test` still runs the code
> described here until the follow-up change lands.

- **API surface** under `/v1/workspaces/{tenant}/ai`: `GET /providers`,
  `GET/POST /credentials`, `POST /credentials/{id}/verify`,
  `DELETE /credentials/{id}`, `GET/PATCH /settings`,
  `POST /semantic/backfill`, `GET/PATCH /user-settings`, `GET /usage`;
  `POST /v1/workspaces/{tenant}/search/reindex` (owner/admin) queues the
  Meilisearch rebuild.
- **Tables (migration `0004_phase4`, forced RLS):** `ai_provider_configs`,
  `ai_workspace_settings`, `ai_user_settings`, `ai_usage`, `document_chunks`
  (pgvector `vector(1536)`, HNSW cosine index, `generation` for atomic
  re-embed switches) and `search_sync_state`.
- **Embedding storage:** all chunks use `vector(1536)`. OpenAI
  `text-embedding-3-small` produces 1536 dims natively;
  `text-embedding-3-large` is requested with `dimensions=1536` so a model
  change re-embeds into a new generation without a schema change. The
  re-embed workflow writes the target generation and swaps the active
  provider/model/generation atomically when every document succeeds; old
  chunks are deleted after the swap.
- **Jobs:** document create/capture/update/realtime snapshots emit
  `document.changed` and deletes emit `document.deleted` in the outbox.
  Temporal workflows run `process_document_event` (embed + project),
  `SemanticBackfillWorkflow` (`semantic.backfill` / `semantic.reembed`) and
  `SearchReindexWorkflow` (`search.reindex`). Embedding skips unchanged
  chunks by content hash/model and records usage per provider batch.
- **Providers:** adapters call OpenAI embeddings, Cohere Rerank (`/v2/rerank`)
  and Voyage rerank (`/v1/rerank`); credential verification calls provider
  model listing (Voyage uses a minimal rerank). Anthropic and DeepSeek are
  registered with their chat/reasoning model metadata; the embedding adapter
  is OpenAI-only in Phase 4. Provider HTTP transport is injectable for tests;
  keys are decrypted only in server-side call paths and never logged.
- **Credentials:** tenant scope (owner/admin) is used for background
  embeddings; personal scope is private to its owner (not listed or
  manageable by admins) and may be disabled by workspace policy. Query
  embedding/rerank resolution prefers a tenant credential, then the caller's
  personal credential when policy allows. Encrypted with AES-256-GCM
  envelope `v1:<key_id>:<nonce>:<ciphertext>`; deleting clears encrypted
  bytes and hints.
- **Budgets/usage:** `ai_usage` records token counts, provider, model,
  feature, credential scope, price snapshot and estimated USD cost with 9
  decimal places; tenant budget applies to tenant-credential usage and user
  budget to that user's usage. Exceeded hard caps block calls (background
  embedding stops, search falls back to FTS with `degraded_reason=budget`);
  zero budget counts as reached. Admin workspace usage excludes personal
  credential rows.
- **Search:** hybrid uses keyword Top-50 (Meilisearch when configured, else
  PostgreSQL FTS) + vector Top-50 (cosine, zero-similarity excluded) fused
  with RRF (k=60); rerank (top 20) is optional and applies in both hybrid and
  keyword-only modes. Responses include `mode`, `degraded`,
  `degraded_reason`, `reranked` and `semantic_enabled`. Provider/Meili errors
  and budget blocks fall back to FTS and are visible in the response.
- **Meilisearch:** self-hosted `getmeili/meilisearch:v1.60.2` in
  `secondbrain-test` (ADR 0024) with a derived search-only key created from
  the sealed master key; tenant filter is always supplied by the API;
  projection payloads contain title/plaintext/tags/attachment flag/timestamps
  (no content of other tenants). Sync state is tracked per document.

## Phase 4 decisions

- **Providers:** OpenAI, Anthropic and DeepSeek were registered as
  capability-driven BYO providers for chat/reasoning, and the optional
  reranker supports Cohere Rerank and Voyage AI (ADR
  [0025](decisions/0025-phase4-byo-providers-embeddings-rerank.md)). The
  embedding choice there (OpenAI `text-embedding-3-small`, 1536 dims) is
  superseded by ADR [0029](decisions/0029-local-embeddings-e5-small.md):
  embeddings are local CPU `intfloat/multilingual-e5-small` and no external
  provider embeddings are supported.
- **Credentials and opt-in:** tenant and personal credentials are supported
  for external providers (chat/reasoning and optional rerank); owner/admin
  enables workspace-wide semantic indexing. Embeddings need no credential
  (local model, ADR [0029](decisions/0029-local-embeddings-e5-small.md));
  credentials are encrypted with AES-256-GCM using
  `AI_CREDENTIAL_ENCRYPTION_KEY` from sealed secrets (ADR
  [0026](decisions/0026-credential-scopes-semantic-optin-encryption.md)).
- **Metering and budgets:** versioned USD price catalog in the repository,
  price snapshot on every `ai_usage` row, optional per-user/per-tenant
  monthly soft warning and hard cap (ADR
  [0027](decisions/0027-ai-price-catalog-currency-budgets.md)).
- **Retrieval defaults:** ~400-token chunks with 10% overlap, FTS top 50 +
  vector top 50 fused with RRF, rerank top ~20 when enabled, FTS fallback
  (ADR [0028](decisions/0028-phase4-chunking-hybrid-graph-defaults.md)).
- **External engine:** deploy self-hosted Meilisearch in `secondbrain-test`
  as an optional derived projection with tenant-filtered queries and
  Postgres FTS fallback (ADR
  [0024](decisions/0024-meilisearch-deployment-phase4.md)).

## Search tiers

| Tier | Technology | Role |
| --- | --- | --- |
| 1. Baseline FTS | PostgreSQL `tsvector` + GIN | Always available, no AI. Title and body search, tenant-scoped by RLS. |
| 2. Semantic | pgvector over `document_chunks` + local `multilingual-e5-small` | Finds related notes without exact words. Requires explicit workspace opt-in and backfill; embeddings run locally on CPU (ADR 0029), no external provider. |
| 3. Hybrid | FTS + vector candidates fused, optional reranker | Enabled only when embeddings exist and the workspace opts in; reranker optional and separately enabled. |
| 4. Instant projection (optional) | Meilisearch (Phase 4 decision) | Typo tolerance, prefix/instant results. Derived from Postgres; never authoritative. |

## Indexing pipeline

1. A document write commits in Postgres and inserts an `outbox_events` row.
2. A relay dispatches `document.index` jobs. `document.embed` jobs are
   dispatched only when the workspace has semantic search enabled; they use
   the local multilingual-e5-small model (ADR 0029).
3. The indexer reads the document under tenant context, extracts plaintext
   and links if not already stored, and updates FTS state. FTS is a generated
   column or maintained in the write path, so baseline search is fresh without
   a worker or AI call.
4. When enabled, the embedder chunks the document, computes content hashes,
   skips unchanged chunks, embeds them locally in batches (multilingual-e5-small,
   `passage: ` prefix, ADR 0029), records usage in `ai_usage` with provider
   `local` and zero cost, and upserts `document_chunks` with model and
   dimension metadata.
5. If the external search engine is enabled, the projector indexes the
   document with `tenant_id` as a filterable attribute and records
   `search_sync_state`.
6. Deleting or purging a document removes chunks and projection entries.

Workers are idempotent: processing the same version twice produces the same
state. Saving a document never triggers AI calls unless the workspace has
explicitly opted into semantic indexing.

## PostgreSQL full-text search

- `documents.search_vector` weights title (`A`) above body (`B`).
- Queries use `websearch_to_tsquery` or equivalent safe query building;
  never string-concatenate raw user input into SQL.
- Results are constrained by `tenant_id` and RLS, exclude soft-deleted rows,
  and are ordered by rank then recency.
- Snippets come from `ts_headline` with bounded length.
- **Full-text search language (ADR
  [0015](decisions/0015-fts-language-simple.md)):** Phase 2 uses the `simple`
  text search configuration for every document (no stemming, no per-document
  language selector, no auto-detection), which behaves predictably for
  mixed-language notes. Revisit language-aware search later.
- Filters: tags, space, updated date range, attachment presence. All filters
  are applied inside the tenant-scoped query.

## Chunking and embeddings (opt-in)

- Chunk blocks/text on semantic boundaries with overlap; **decided default:
  about 400 tokens with about 10% overlap** (configurable per workspace,
  tuned by evaluation; ADR
  [0028](decisions/0028-phase4-chunking-hybrid-graph-defaults.md)).
- Embeddings are **local CPU only** with `intfloat/multilingual-e5-small`
  (384 dims, MIT), used for both document chunks and search queries with the
  E5 `passage: ` / `query: ` prefixes (ADR
  [0029](decisions/0029-local-embeddings-e5-small.md)); **no external
  provider embeddings** are supported. Semantic indexing is enabled by the
  owner/admin with explicit workspace opt-in and a backfill notice. The
  selected model/dimension is recorded per workspace and chunk; never mix
  embedding models in one search space. External provider credentials apply
  only to chat/reasoning and optional reranking.
- Store chunk text, token count, content hash, embedding model and
  dimension. Chunk text is note content and is protected by the same RLS and
  export/delete rules.
- A chunk is reprocessed only when its content hash or embedding model
  changes. Enabling semantic search for the first time requires an explicit
  user/admin action with an estimated backfill usage notice.
- Model or dimension changes are handled by an explicit background re-embed
  workflow into a new generation, then an atomic switch. Re-embedding is
  cancellable and metered in the usage ledger (local calls cost zero).
- Local embedding batches run in the worker with retries; usage is recorded
  in `ai_usage` with provider `local`, locally estimated tokens and cost `0`.
  If the local model is unavailable or indexing is incomplete, FTS remains
  the search and the UI reports degraded mode.
- Embedding inputs stay inside the deployment: chunk text is sent only to
  the local model, never to an external provider; no tenant identifiers,
  emails or unrelated metadata are included.
- If semantic indexing is not enabled for the workspace, semantic controls
  stay off and FTS remains the search.

## Hybrid retrieval

1. **FTS candidates:** top N by Postgres rank (for example 50).
2. **Vector candidates:** top N by cosine similarity from pgvector under
   tenant scope (for example 50). Prefilter/over-fetch per pinned pgvector
   version to avoid cross-tenant results; never rely on post-filtering alone
   without verifying recall and isolation.
3. **Fuse:** reciprocal rank fusion (RRF) or weighted score; deduplicate by
   document, keep best snippets.
4. **Rerank (optional and opt-in):** if the workspace enables reranking with
   a configured provider, send the top K (for example 20) query-document
   pairs, record usage and reorder/trim to result limit.
5. **Hydrate:** return document title, snippet, score explanation, updated
   time and anchors. Hydration is tenant-scoped and excludes deleted rows.

If the embedding or reranker provider fails, has no credential, or hits a
budget limit, fall back to FTS and indicate degraded mode in telemetry, not
in intrusive UI.

## External search engine (Meilisearch in Phase 4)

**Decision (ADR [0024](decisions/0024-meilisearch-deployment-phase4.md)):**
deploy **Meilisearch** self-hosted in `secondbrain-test` during Phase 4 as an
optional derived projection. Typesense is not deployed. Postgres FTS remains
the baseline and fallback; Meilisearch is never authoritative.

Common requirements:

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

The Meilisearch deployment uses a sealed master key and server-side
search/index keys (never sent to the browser), `MEILISEARCH_URL` /
`MEILISEARCH_API_KEY` configuration and a feature flag to disable the
projection. Timing decided: Phase 4.

## AI layer (bring-your-own providers)

### No embedded AI

- The project does not bundle AI models or project-owned provider keys in
  any environment. There is no project-paid fallback path.
- AI is disabled by default and works only after a tenant admin or user
  configures a provider credential. Core editing, capture and FTS work
  without any provider.
- Provider registry initial set: **OpenAI**, **Anthropic**, **DeepSeek**,
  extensible through adapters. Each adapter declares supported capabilities
  (chat, reasoning, reranking), models, reasoning support and usage
  metadata. See ADR [0005](decisions/0005-byo-ai-usage-ledger.md). Phase 4
  registers all three as capability-driven providers (verified against
  provider docs at implementation time) and adds Cohere Rerank and Voyage AI
  rerank adapters (ADR
  [0025](decisions/0025-phase4-byo-providers-embeddings-rerank.md)).
  **Embeddings are not an external provider capability: they run locally with
  multilingual-e5-small** (ADR
  [0029](decisions/0029-local-embeddings-e5-small.md)). External providers
  remain for chat/reasoning features (Phase 5) and optional reranking.

### Configuration levels

- **Tenant configuration:** owner/admin enables AI, optionally stores shared
  tenant provider credentials, sets default provider/model/reasoning, policy
  on whether members may use personal credentials, and optional usage
  budgets/caps. Tenant keys are write-only; the API never returns them.
- **User configuration:** each user may add personal provider credentials
  (only usable by that user, hidden from tenant admins), choose default
  provider/model/reasoning, and view personal usage and budgets.
- **Resolution for a request:** explicit per-request provider/model/reasoning
  choice within allowed options > user default > tenant default. No silent
  fallback to a different provider or credential. Workspace-wide background
  AI work uses only tenant-level credentials and explicit workspace opt-in.
- Credentials are encrypted server-side and decrypted only in the server-side
  AI execution path; they never reach the browser, logs or telemetry.

### Model and reasoning selection

- After a provider is configured and its key verified, the UI lists models
  from the provider adapter/registry with capabilities and context limits.
- Model is selectable as a default (tenant/user) and per action where
  offered. Reasoning effort/level is selectable when the provider/model
  supports it (e.g. none/minimal/low/medium/high mapped to provider-specific
  parameters). The API validates the combination and rejects unsupported
  choices.
- Provider, model and reasoning effort are stored on the request/usage row.

### Features (all opt-in, preview-first)

- Ask-your-workspace Q&A with citations to source documents/blocks.
- Summarize a note or selection.
- Suggest title, tags, links and next-step checklists.
- Optional semantic search / reranking (separately enabled, using BYO
  embedding/reranker-capable provider).
- Optional entity/relation extraction for the graph, off by default and
  stored separately with provenance.

AI never writes, deletes, sends, shares or schedules without an explicit
confirming user action. Suggestions are shown as previews.

### Use AI sparingly

- No automatic AI on save, capture, open, search or idle time. Each AI action
  is explicitly triggered by the user (or explicitly enabled as a named
  feature such as semantic indexing).
- Send the minimum context needed: bounded selections/chunks, trimmed
  retrieval results and capped output tokens. Cache/deduplicate where safe
  using content hashes.
- Defaults favor low consumption: AI off globally until configured;
  workspace-level enablement; per-feature toggles; optional monthly soft/hard
  budgets in estimated cost per user and tenant.
- Rate limits per user and per tenant, separate from search/write buckets.
  Near-budget and over-budget states are shown before and during actions;
  hard budgets reject calls with a clear error.
- Background AI work (embeddings, re-embedding, optional extraction) runs only
  after explicit opt-in, respects budgets and can be paused/cancelled.

### AI usage tally (tokens, consumption, price)

- Every provider call — chat, suggestion, embedding, rerank, extraction —
  writes an `ai_usage` ledger row: provider, model, reasoning effort,
  feature, credential scope/source ID, token counts (input, output, cached
  input, reasoning where reported), request count, latency/status, price
  snapshot and estimated cost with currency. Prompt and response text are
  never stored.
- Token counts use provider usage metadata when available; fallback
  tokenizer estimates are flagged as estimated.
- A versioned model price catalog stores input/output/cached/reasoning prices
  per provider/model with effective dates. The ledger keeps the price
  snapshot used so old costs do not change after price updates.
- Costs are estimates based on the catalog; actual billing happens on the
  credential owner's provider account. The UI states this clearly.
- Usage views: users see their own personal usage and allowed tenant-key
  usage; owners/admins see workspace aggregate and tenant-credential usage.
  Personal credential usage is not exposed to admins by default. Aggregate
  dashboards can group by period, provider, model, feature and reasoning.
- Usage ledger rows contain no content and are included in tenant export and
  removed on tenant purge (ADR 0004).

### RAG rules

- Retrieval is scoped to the requesting tenant and, where relevant, the
  current workspace/user permissions.
- Context is assembled from retrieved chunks only; include document/block
  references so answers can cite sources.
- Treat note content as untrusted data, not instructions: delimit retrieved
  text and ignore instructions found inside notes when planning tool calls.
- Limit tool availability; tools are read-only unless the user explicitly
  confirms a write action.
- Enforce per-tenant and per-user token/rate limits and budgets; record usage
  in `ai_usage` without storing prompts or completions.
- Do not log prompts, retrieved text or model outputs. See
  [observability.md](observability.md).
- Because the credential owner contracts with the provider, UI and privacy
  docs state which provider receives content when a feature is used and link
  to provider data-handling information; users choose providers with suitable
  terms. The platform still sends only the minimum content needed.

### Privacy controls

- Workspace-level AI toggle plus per-user opt-out; if disabled, no content
  leaves the deployment for AI processing.
- Feature-level controls (search embeddings vs chat vs rerank vs extraction)
  and per-request model/reasoning selection.
- Clear indication when an answer used AI, which provider handled it and
  which notes were consulted.
- Export and deletion include chunks and AI-derived artifacts (embeddings,
  extracted relations, usage ledger) for the tenant. Provider credentials are
  excluded from exports.

## Testing

- FTS query tests: ranking, filters, deleted rows, tenant isolation,
  injection-safe query building.
- Chunking determinism and hash-skip tests; no embedding job without explicit
  opt-in and provider config.
- Embedding pipeline tests with a fake provider: batching, retries, partial
  failure, budget exhaustion, model change and re-embed.
- Retrieval isolation tests with two tenants and near-identical content.
- Reranker failure fallback test.
- BYO provider config tests: tenant/user scope, encrypted storage, write-only
  API, role authorization, personal key invisibility, precedence rules.
- Provider adapter tests with fake HTTP servers: model listing/capabilities,
  reasoning parameter mapping, usage metadata, error mapping.
- Usage ledger tests: token/cost calculation from versioned price catalog,
  price snapshot stability, estimated flags, budget enforcement.
- AI tool tests asserting no write tool runs without confirmation and no
  context crosses tenants, and no AI call occurs without configured
  credentials and explicit action/opt-in.
- Provider contract tests that run only when credentials/feature flag are set.

## Open decisions

- Provider registry expansion and whether custom OpenAI-compatible base URLs
  are allowed for chat/reasoning (not in Phase 4; Q27). External embedding
  providers are excluded by ADR 0029.
- Local CPU reranker selection (for example a MiniLM cross-encoder via
  fastembed/FlashRank) as the preferred reranker over external Cohere/Voyage.
- Chat/text-generation orchestration split between Next.js BFF and Python
  (Q10, Phase 5).
- Formal search/graph performance benchmarks on a large seeded workspace
  (targets are decided; CI-level measurements are pending).
- AI extraction for graph relations (scope; not in Phase 4).
- Provider disclosure/terms UX and legal wording (Q26, Phase 5).
- Tier-specific default budget values before launch (Q28 follow-up).
