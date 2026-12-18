# 0015 — Full-text search uses the `simple` configuration

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Notes contain mixed languages (for example English, Spanish and German).
PostgreSQL text search configurations are language-specific, while `simple`
does tokenization without stemming. Open question: Q11.

## Options considered

1. `simple` configuration for all notes — predictable, no stemming, works for
   mixed-language workspaces.
2. Per-document language selector — language-aware stemming, more UI and
   edge cases.
3. Auto-detect language on save — can misclassify short or mixed notes.

## Decision

Use the **`simple` text search configuration for all documents in Phase 2**:

- `documents.language` stays `simple`.
- `search_vector` uses `to_tsvector('simple', ...)` with title weight A and
  body weight B.
- Queries use `websearch_to_tsquery('simple', ...)`.
- No per-document language selector and no language auto-detection in Phase 2.

Revisit stemming/language-aware search later if measurements show recall
problems; a future change would be a background reindex migration.

## Consequences

- Search behaves the same for every note language and mixed-language notes.
- Word forms are not stemmed; exact tokens and prefixes still match.
- Future language-aware search requires a migration/reindex, tracked then.

## Verification

- FTS tests use `simple` queries for title/body matches, filters, deleted-row
  exclusion and tenant isolation.
