# 0024 — Deploy Meilisearch as the optional Phase 4 search projection

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Open question Q7 asked whether to keep Postgres FTS only or add an external
search engine for typo tolerance, prefixes and instant results. The baseline
Postgres FTS (with `simple` configuration, ADR 0015) always remains available
and is the fallback. Meilisearch and Typesense were the candidates.

## Options considered

1. Defer any external engine; keep Postgres FTS and pgvector hybrid only.
2. Deploy Meilisearch (self-hosted) in Phase 4 as a derived projection.
3. Deploy Typesense in Phase 4 as a derived projection.

## Decision

Deploy **Meilisearch** self-hosted in the `secondbrain-test` namespace during
Phase 4. Typesense is not deployed.

- Meilisearch is an **optional, derived projection**, never authoritative;
  Postgres remains the source of truth and FTS fallback.
- Documents are projected through outbox jobs with `search_sync_state`;
  projection can be disabled with a feature flag and rebuilt per tenant or
  in full, resumably and rate-limited.
- Every projected document and every query filters on `tenant_id` as a
  filterable attribute. The API supplies the tenant filter from the
  authenticated session; it never accepts a tenant filter from the client.
- Runtime Meilisearch API keys are least privilege (search-only vs indexing)
  and stay server-side (API/BFF); the browser never receives a key. The
  Meilisearch master key and derived keys are provisioned via sealed secrets
  (`MEILISEARCH_API_KEY` / `MEILISEARCH_URL` configuration).
- Indexed fields are bounded to document metadata and plaintext (title, body,
  tags, space, timestamps, language); no attachment bytes and no embeddings.
- If Meilisearch is down or disabled, search falls back to Postgres FTS and
  marks degraded mode in telemetry rather than blocking search.
- Deleting or purging a document removes its projection entry; reindexing
  rebuilds from Postgres.

## Consequences

- `secondbrain-test` gains a Meilisearch workload, its storage and key
  management; it must not become durable truth.
- Indexing failures are observable and retryable through the outbox; search
  quality/latency is evaluated against Postgres FTS in Phase 4.
- The API and BFF gain Meilisearch client configuration and projection job
  handlers behind a feature flag.

## Verification

- Integration tests against a real Meilisearch container/service for
  indexing, updates, deletes, reindex and tenant-filtered queries.
- Cross-tenant isolation test: a query in tenant A never returns tenant B
  documents, including with crafted filters.
- Fallback test: with Meilisearch unavailable, search returns Postgres FTS
  results.
- Key-handling tests prove no Meilisearch key reaches the browser or logs.
