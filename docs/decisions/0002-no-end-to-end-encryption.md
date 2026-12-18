# 0002 — No end-to-end encryption

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Second Brain's core features depend on server-side processing: PostgreSQL
full-text search, chunking and embeddings, reranking, AI answers grounded in
workspace notes, link extraction and attachment previews. End-to-end
encryption (E2EE) would make the service unable to read note and attachment
content, removing those features or pushing them entirely to the client.

Open question: Q20.

## Options considered

1. No end-to-end encryption. Transport encryption (TLS) and encryption at rest
   apply, but the service can read content to provide search, AI and previews.
2. E2EE for all content. Stronger confidentiality against the operator, but
   incompatible with server-side FTS, embeddings, AI and previews.
3. Optional encrypted notebooks alongside normal notes. Extra key management
   and UX complexity; search/AI unavailable inside encrypted notebooks.

## Decision

No end-to-end encryption. The service can read workspace content in order to
provide search, embeddings, AI features and previews, under the access-control
and tenant-isolation rules in [multi-tenancy](../multi-tenancy.md) and
[security-privacy](../security-privacy.md). TLS in transit and encryption at
rest remain required infrastructure properties.

No encrypted-notebook mode is planned for the initial product.

## Consequences

- Server-side search, AI retrieval and preview generation remain possible.
- Users must be told plainly in privacy documentation that content is not
  end-to-end encrypted and that the service can read it.
- AI providers receive only the minimum content described in the privacy
  design, and AI remains opt-in per workspace.
- A future encrypted-notebook feature would be a separate design with its own
  ADR and explicit limitations.

## Verification

- `docs/security-privacy.md` states the decision and trade-off.
- `docs/realtime.md` references the decision.
- `docs/open-questions.md` marks Q20 decided.
- Privacy documentation before launch repeats the limitation in user-facing
  terms (phase 6 exit criteria).
