# 0030 — Local CPU reranking with ms-marco-MiniLM-L-6-v2; external embedding and rerank providers removed

- Status: Accepted
- Date: 2026-12-20
- Deciders: repository owner (kerk1v)
- Refines [0029](0029-local-embeddings-e5-small.md) and supersedes the reranker
  and reranker-provider portions of ADR
  [0025](0025-phase4-byo-providers-embeddings-rerank.md)

## Context

ADR [0029](0029-local-embeddings-e5-small.md) chose local CPU embeddings
(`intfloat/multilingual-e5-small`, 384 dims) and no external embedding
providers, and left local reranking as the recommended next step. The
repository owner now wants the optional reranker to run locally too, using the
`ms-marco-MiniLM` cross-encoder (the "marco-MiniLM" model), and external
embedding/rerank providers removed.

Facts checked on 2026-12-20:

- `Xenova/ms-marco-MiniLM-L-6-v2` is the ONNX conversion of
  `cross-encoder/ms-marco-MiniLM-L-6-v2` (Apache-2.0 base model), a 6-layer
  MiniLM cross-encoder: ~91 MB fp32 ONNX, ~23 MB quantized. It scores
  (query, passage) pairs directly; it is CPU-fast for the top ~20 candidates.
- fastembed `TextCrossEncoder` supports `Xenova/ms-marco-MiniLM-L-6-v2` out of
  the box (ONNX Runtime, no GPU).
- Local models eliminate the remaining external-provider dependency from the
  search stack: no keys, no per-token cost, no third-party note-content egress
  for semantic search or reranking.
- Cross-encoder rerank quality is English-centric (the MS MARCO passage
  model). It remains an optional layer on top of hybrid RRF results; semantic
  and keyword search work without it.
- External cloud rerankers (Cohere Rerank, Voyage AI rerank) from ADR 0025 are
  no longer offered. External BYO providers remain only for Phase 5
  chat/reasoning features (OpenAI, Anthropic, DeepSeek).

## Options considered

1. Keep Cohere/Voyage as optional external rerankers and add local as another
   option.
2. Local-only reranking with `ms-marco-MiniLM-L-6-v2`, no external rerank
   providers (selected).
3. Remove reranking entirely.

## Decision

- **Reranking is optional, opt-in and local CPU only**, using the
  `ms-marco-MiniLM-L-6-v2` cross-encoder through fastembed/ONNX Runtime
  (artifact `Xenova/ms-marco-MiniLM-L-6-v2`, registered as model
  `ms-marco-MiniLM-L-6-v2` in the local provider). It reorders the top ~20
  fused candidates when a workspace explicitly enables reranking; failure or
  an unavailable model falls back to the fused ordering with a degraded
  reason.
- **No external embedding or rerank providers.** The provider registry
  exposes embeddings and rerank only under the local provider; OpenAI,
  Anthropic and DeepSeek remain credentialed providers for chat/reasoning
  (Phase 5) only. Cohere and Voyage are removed from the registry, adapters,
  pricing catalog, credential UI and tests.
- **Local provider has no credentials and no cost.** It is not configurable
  through the BYO credential flow; both local models ship/run via fastembed
  with a persistent model cache (baked into the image or a mounted volume).
  Local usage is recorded in `ai_usage` with provider `local`, locally
  estimated tokens and estimated cost `0`; it does not consume provider
  budgets. Workspace budgets apply only to external provider calls.
- **Storage and settings:** chunk embeddings use `vector(384)` (ADR 0029);
  workspace settings default `embedding_provider=local`,
  `embedding_model=intfloat/multilingual-e5-small`,
  `rerank_provider=local`, `rerank_model=ms-marco-MiniLM-L-6-v2`. Enabling
  semantic search or reranking requires no credential, only owner/admin
  opt-in.
- **Implementation:** this ADR is implemented in the same change: migration
  `0005_phase4_local_models` resets chunk storage for 384-dim local vectors
  (tables are derived; enabled workspaces get a `semantic.backfill` event),
  local model runtime in the API/worker, local adapters with E5
  `query:`/`passage:` prefixes, and UI/registry/credential simplification.

## Consequences

- The entire search stack (FTS, Meilisearch projection, local semantic
  embeddings, local reranking, graph) runs without any external AI provider,
  API key, cost or note-content egress.
- API and worker images/volumes need the local model cache (~220 MB for both
  models) and a few hundred MB RAM when loaded; CPU use is modest for query
  embeddings and top-20 reranking.
- English-only MS MARCO reranker may be weaker on Spanish notes; it is
  optional and falls back to hybrid RRF ordering, and a multilingual
  cross-encoder can replace it later without schema change.
- External providers remain only for explicit chat/reasoning features in
  Phase 5 under the existing BYO rules.

## Verification

- Local embedding tests: 384-dimension deterministic vectors, E5 prefixes,
  no network calls when a fake runtime is injected.
- Local rerank tests: scores order top candidates, feature opt-in gate,
  failure fallback and zero-cost usage rows (provider `local`).
- Registry/API/UI tests: no external embedding or rerank capability; local
  semantic search and reranking work with no provider credentials; external
  provider credentials are chat/reasoning only.
- Live check on `secondbrain-test`: enable semantic search and reranking with
  no AI credentials, worker embeds documents and reranks top candidates, and
  search returns hybrid results without degraded mode.
