# 0025 — Phase 4 BYO provider registry: capability-driven OpenAI, Anthropic and DeepSeek; OpenAI embeddings; Cohere and Voyage rerankers

- Status: Accepted; the external embedding provider decision is superseded by
  [0029](0029-local-embeddings-e5-small.md)
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

> **Superseded in part:** ADR [0029](0029-local-embeddings-e5-small.md) replaces
> external provider embeddings with local CPU embeddings
> (`intfloat/multilingual-e5-small`, 384 dims), and ADR
> [0030](0030-local-reranker-ms-marco-minilm.md) replaces Cohere/Voyage
> rerankers with the local CPU `ms-marco-MiniLM-L-6-v2` cross-encoder. The
> provider registry for chat/reasoning providers and credential handling from
> this ADR remain in force.

## Context

ADR [0005](0005-byo-ai-usage-ledger.md) established bring-your-own AI:
providers are configured per tenant or user, are never bundled, and every
call is metered. Phase 4 needs concrete provider adapters for semantic
indexing (embeddings) and optional reranking, plus the provider registry and
model metadata that Phase 5 chat features will build on.

The repository owner corrected the planning assumption that Anthropic and
DeepSeek are "chat-only" and requires both to remain first-class configured
providers. Provider documentation was checked on 2026-12-18: Anthropic's
embeddings guide states that Anthropic does not offer its own embedding model
and recommends Voyage AI; the DeepSeek API reference lists no embedding
endpoint. The registry therefore treats capabilities as adapter metadata
verified against provider documentation at implementation time, not as a
hard-coded chat-only label.

## Options considered

1. **Registry scope** — register only providers with known Phase 4 embedding
   endpoints; register OpenAI, Anthropic and DeepSeek now with
   capability-driven adapters; wait for Anthropic/DeepSeek embedding
   endpoints before registering them.
2. **Embedding provider** — OpenAI embeddings; Cohere; Voyage AI;
   custom OpenAI-compatible endpoint.
3. **Reranker** — include opt-in BYO reranking in Phase 4 (Cohere Rerank,
   Voyage AI); defer reranking to Phase 5.

## Decision

- **Registry: OpenAI, Anthropic and DeepSeek are registered as BYO providers
  in Phase 4.** Each provider adapter declares capabilities (at minimum
  credentials/model listing and the capabilities its API verifies as
  available, such as chat, embeddings, reranking, reasoning support) and
  model metadata. Credentials and model/reasoning selection are stored per
  tenant or user; reasoning levels are mapped per provider/model and
  unsupported combinations are rejected server-side. Providers are not
  labeled or excluded as "chat-only"; if their APIs expose additional
  endpoints at implementation time, the adapter may declare them after
  verification against provider documentation.
- **Embedding provider implemented in Phase 4: OpenAI.** Default model
  `text-embedding-3-small` (1536 dimensions); `text-embedding-3-large` is
  selectable from the registry. A workspace index uses one embedding model
  and dimension; a model/dimension change requires the explicit re-embed
  workflow with atomic switch. Cohere embeddings, Voyage embeddings and
  custom OpenAI-compatible endpoints are not implemented in Phase 4 (the
  registry stays extensible; Q27 remains open for later).
- **Reranking is included in Phase 4 as an optional, opt-in layer** with
  **Cohere Rerank** and **Voyage AI rerank** adapters. Reranking is off by
  default; when enabled it receives the top ~20 fused candidates, is
  metered in the usage ledger, and failure/budget exhaustion falls back to
  RRF/FTS results. Jina AI rerank and custom rerank endpoints are not
  implemented in Phase 4.
- Chat-UI features remain Phase 5; Phase 4 uses the registry for
  embeddings and reranking only.

## Consequences

- Provider adapters share a common interface and fake-HTTP contract tests;
  credentials never reach the browser and model/reasoning choice is
  validated server-side.
- Anthropic and DeepSeek credentials can be configured and model lists
  shown now; embedding/rerank capabilities depend on what their adapters
  can verify against their APIs.
- Embedding dimensions are fixed per workspace/index; pgvector storage and
  re-embed migrations must account for OpenAI's 1536/3072 dimensions.

## Verification

- Registry tests for capability metadata, model listing and model/reasoning
  validation per provider.
- Fake-provider tests for OpenAI embeddings (batching, token usage, error
  mapping) and Cohere/Voyage rerank (usage, failure fallback, opt-in gate).
- Tests prove no embedding/rerank call occurs without configured credentials
  and explicit enablement, and unsupported provider/capability combinations
  are rejected.
- Credential APIs are write-only and never return keys; logs/telemetry tests
  assert no secrets appear.
