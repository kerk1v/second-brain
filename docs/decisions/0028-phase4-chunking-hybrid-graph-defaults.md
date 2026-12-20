# 0028 — Phase 4 retrieval defaults: chunking, hybrid fusion, reranking and graph limits

- Status: Accepted; the embedding-model/dimension default is superseded by
  [0029](0029-local-embeddings-e5-small.md)
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

> **Superseded in part:** ADR [0029](0029-local-embeddings-e5-small.md) replaces
> the OpenAI `text-embedding-3-small` (1536 dims) embedding default with the
> local CPU `intfloat/multilingual-e5-small` model (384 dims). Chunk size and
> overlap, hybrid fusion, rerank depth and graph limits remain in force.

## Context

Phase 4 implements embeddings, hybrid retrieval, optional reranking and the
graph. Implementation needs concrete initial defaults so the pipeline and
performance tests are deterministic; these stay configurable/tunable where
noted.

## Decision

- **Chunking:** split plaintext on semantic boundaries (blocks/paragraphs)
  targeting about 400 tokens per chunk with about 10% overlap. Store
  `chunk_index`, `token_count`, `content_hash`, embedding model and
  dimensions. Unchanged content hashes are skipped, so re-saving a note does
  not re-embed unchanged chunks. Chunking parameters are configurable per
  workspace and tuned by evaluation.
- **Embedding model default:** OpenAI `text-embedding-3-small` (1536
  dimensions) for new semantic indexes; `text-embedding-3-large` is
  selectable with the explicit re-embed workflow. One embedding model and
  dimension per workspace index; never mix models in one search space.
- **Hybrid retrieval:** FTS top 50 candidates and vector top 50 candidates
  (cosine similarity, tenant-scoped), fused with reciprocal rank fusion,
  deduplicated by document keeping the best snippets. If embeddings are not
  enabled or the provider fails, return FTS results. When reranking is
  explicitly enabled with a configured provider, send the top ~20 fused
  candidates to the reranker, meter the call and trim to the requested result
  limit; reranker failure falls back to the fused results.
- **Graph limits:** local graph default depth 1 (depth 2 selectable), local
  node cap 150, workspace graph default node cap 300; server returns
  truncation metadata and bounded node/edge lists. Graph routes use the
  accessible connections/backlinks list as the keyboard equivalent.
- **Performance targets for Phase 4 tests:** Postgres FTS search p95 ≤ 200 ms
  server-side on a representative seeded workspace; hybrid API overhead p95
  ≤ 500 ms excluding provider network time; local graph query p95 ≤ 200 ms;
  workspace graph at the cap remains interactive with reduced motion
  respected. Measurements are recorded and tuned if the target corpus
  justifies different values.

## Consequences

- Chunk/vector tables and jobs are deterministic and testable without real
  provider calls (fake provider adapters).
- Cost of initial backfill is predictable from token counts and the price
  catalog; changing the embedding model requires re-embedding and an atomic
  switch.
- Graph queries are bounded server-side so a large workspace cannot produce
  an unbounded response or canvas.

## Verification

- Chunking determinism tests (boundaries, overlap, token estimates,
  hash-skip).
- Hybrid retrieval tests with seeded vectors: RRF ordering, deduplication,
  tenant isolation, FTS fallback and rerank fallback.
- Performance test commands/benchmarks documented and run in CI or reported
  per release; graph list/list-alternative accessibility test.
