# Architecture decision records

Design choices that affect more than one subsystem are recorded as ADRs so the
reasoning outlives the conversation that produced it.

## When to write one

- Choosing between the alternatives listed in
  [open-questions.md](../open-questions.md).
- Changing a previously accepted decision.
- Introducing a new external dependency, data store or trust boundary.

Small implementation details do not need an ADR.

## Lifecycle

- **Proposed** — written for discussion; not binding.
- **Accepted** — decision in force; update the affected design docs and mark
  the item in `open-questions.md` as decided.
- **Rejected** — kept for history with the reason.
- **Superseded** — replaced by a newer ADR; link both.

## Filename and format

`NNNN-short-title.md`, zero-padded and sequential (for example
`0001-python-web-framework.md`).

```markdown
# NNNN — Title

- Status: Proposed | Accepted | Rejected | Superseded by NNNN
- Date: YYYY-MM-DD
- Deciders: names or roles

## Context

What problem or constraint requires a decision. Include the facts that bound
the options (tenant isolation, ADHD UX, stack constraints, operations).

## Options considered

1. Option A — description, pros, cons.
2. Option B — description, pros, cons.

## Decision

The chosen option, stated plainly, or "pending" while Proposed.

## Consequences

What becomes easier, what becomes harder, follow-up work, migration or
rollback implications.

## Verification

How the implementation will prove the decision works (tests, benchmarks,
operational checks).
```

## Current records

- [0001 — MIT License](0001-mit-license.md) — Accepted
- [0002 — No end-to-end encryption](0002-no-end-to-end-encryption.md) — Accepted
- [0003 — SaaS with subscription tiers](0003-saas-subscription-tiers.md) — Accepted
- [0004 — Unlimited data retention with tier-based volume limits](0004-unlimited-data-retention.md) — Accepted
- [0005 — Bring-your-own AI providers with usage ledger](0005-byo-ai-usage-ledger.md) — Accepted
