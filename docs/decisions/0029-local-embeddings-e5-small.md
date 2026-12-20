# 0029 — Local CPU embeddings with multilingual-e5-small; no external embedding providers

- Status: Accepted; implemented together with [0030](0030-local-reranker-ms-marco-minilm.md) (migration `0005_phase4_local_models`)
- Refined by: [0030](0030-local-reranker-ms-marco-minilm.md) (local reranker, external embed/rerank providers removed)
- Date: 2026-12-20
- Deciders: repository owner (kerk1v)
- Supersedes: the embedding-provider and embedding-dimension portions of ADR
  [0025](0025-phase4-byo-providers-embeddings-rerank.md) and ADR
  [0028](0028-phase4-chunking-hybrid-graph-defaults.md)

## Context

Phase 4 (ADRs 0025 and 0028) implemented semantic search with OpenAI
`text-embedding-3-small` as the only embedding model and fixed pgvector
storage at `vector(1536)`, with Cohere/Voyage kept as optional rerankers.
After reviewing the integration, the repository owner rejected external
provider embeddings and chose a local CPU model, `intfloat/multilingual-e5-small`.

Facts that bound the decision (checked 2026-12-20):

- The product is bilingual (English and Spanish) and the deployment must work
  without any AI provider account, key or per-token cost.
- `intfloat/multilingual-e5-small` is MIT-licensed, 384-dimensional, supports
  about 100 languages including Spanish, and has ONNX weights (~118 MB
  quantized, ~470 MB fp32). It runs on CPU with ONNX Runtime / fastembed;
  fastembed documents it as a registrable custom ONNX model.
- The test cluster node has 12 CPU cores and ~64 GB RAM with large headroom
  and no GPU.
- External embedding providers add vendor dependency, billing, rate limits and
  data-egress for search: Anthropic and DeepSeek offer no embedding API;
  Cohere trial keys are free but not licensed for production; Voyage AI gives
  one-time free tokens (200M) rather than a recurring free tier.
- Sending every note chunk and every search query to a third party conflicts
  with the "own your data" goal for a core navigation feature such as search.

## Options considered

1. Keep external BYO embeddings (OpenAI, optionally Cohere/Voyage).
2. Local CPU embeddings as the only embedding provider.
3. Local CPU embeddings by default with external BYO embeddings as an option.

Local model candidates: `intfloat/multilingual-e5-small` (384, MIT,
bilingual, ~118 MB quantized ONNX); `BAAI/bge-small-en-v1.5` (384, MIT,
English, ~133 MB ONNX, fastembed default); `nomic-ai/nomic-embed-text-v1.5`
(768, Apache-2.0, 2048-token context, English-focused); `mixedbread-ai/mxbai-embed-large-v1`
(1024, heavier); `sentence-transformers/all-MiniLM-L6-v2` (384, English baseline).

## Decision

- **Embeddings are local CPU only. No external provider embeddings.** The
  provider registry, adapters, credential UI and settings expose no embedding
  capability for OpenAI, Cohere, Voyage or any other external provider, and
  adding one later requires a new ADR.
- **Embedding model: `intfloat/multilingual-e5-small`** (384 dimensions, MIT),
  run with ONNX Runtime on CPU (fastembed in the Python code). The model
  artifact is fetched at build time or from a persistent model cache; note
  content never leaves the deployment for embedding. E5 prefixes are applied
  in the adapter: `query: ` for search queries and `passage: ` for document
  chunks. Chunks stay at about 400 tokens with 10% overlap (ADR 0028) and are
  clamped to the model's 512-token context.
- **Storage is dimension-aware.** Embeddings for the active model use
  `vector(384)`; chunk rows and the active embedding generation record the
  model and dimension. Changing the embedding model (for example a future
  larger local model) uses the existing re-embed workflow: new generation,
  backfill, atomic switch, then cleanup of the old generation. The fixed
  `vector(1536)` schema from migration `0004_phase4` is replaced by migration
  in the follow-up implementation.
- **Where inference runs:** the Python API process embeds search queries with
  the same local model (one short query per search); the Temporal worker
  embeds document chunks in batches. Both use a shared local adapter. If CPU
  contention later justifies it, a single internal local-embedding service can
  replace in-process inference without changing the interface.
- **Opt-in and metering are unchanged:** semantic indexing remains opt-in and
  enabled by the owner/admin, with a backfill estimate/notice. Local calls are
  recorded in `ai_usage` with provider `local`, locally estimated token counts
  and estimated cost `0` so consumption, latency and token volume remain
  visible; they do not consume provider budgets.
- **Reranking is refined by ADR [0030](0030-local-reranker-ms-marco-minilm.md):**
  the optional reranker is local CPU `ms-marco-MiniLM-L-6-v2`; Cohere/Voyage
  rerankers are removed and external providers are chat/reasoning only.

## Remaining role of external AI providers

External providers are no longer needed for search, semantic indexing or
reranking. They remain useful only where generation or reasoning quality
matters and a user explicitly invokes it:

- Phase 5 chat features: ask-your-workspace with citations, summaries,
  title/tag/link/next-step suggestions, and optional entity/relation
  extraction. These need a generative model; a small CPU LLM is possible but
  much weaker and slower than cloud LLMs.
- Optional cloud reranking, if a workspace prefers it over the local reranker.

Providers stay bring-your-own, opt-in, metered and never required. A user
without any provider credentials still gets full-text search, graph,
collaboration, capture and local semantic search.

## Consequences

- Semantic search works with no AI account, no API key, no per-token cost,
  no rate limits and no provider outage paths; note content is not sent to a
  third party for search. The only fallback path remains an unavailable or
  still-indexing local model.
- Implemented in migration `0005_phase4_local_models`: external embedding
  capability is removed from the registry/adapters/settings/UI; local
  embedding runtime (fastembed, Xenova/multilingual-e5-small quantized ONNX
  artifact registered under the `intfloat/multilingual-e5-small` model id)
  runs in API/worker with a mounted model cache; chunk storage is
  `vector(384)` with generation-based re-embed; tests and docs updated.
- Resource footprint: API and worker each load the embedding runtime and
  weights (roughly a few hundred MB RAM); CPU is used for query embedding
  (small) and chunk backfill (batched in the worker). Model weights need a
  writable cache or a baked-in path.
- Revisit if evaluation shows the local model is insufficient for the
  workspace languages or corpus scale. Any external embedding provider needs
  a new ADR.

## Verification

- Local adapter tests: deterministic 384-dimension vectors with the E5
  query/passage prefixes; no network calls.
- Tests proving external embedding capability is absent from the registry,
  settings UI and API; semantic search works with no provider credentials.
- Migration and re-embed tests for dimension-aware storage and generation
  switch.
- Live check on `secondbrain-test`: semantic search enabled without any AI
  credentials, chunks embedded by the worker, hybrid search returning
  results, container memory/CPU within limits.
