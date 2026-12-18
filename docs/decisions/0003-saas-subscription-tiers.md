# 0003 — SaaS with subscription tiers

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Second Brain is a multi-tenant knowledge application intended to be offered
as a hosted service. Data volume (notes, versions, attachments, embeddings)
and AI usage have real per-workspace cost, so the business model must connect
to per-tenant entitlements and quota enforcement.

Open question: Q18 (Billing and plans). The owner's answer was given as
"Q19: SaaS" in chat; in `open-questions.md` Q18 is the billing/plans question
and Q19 is viewer/member permissions, which remains open.

## Options considered

1. Self-hosted only, no billing — simple, but no SaaS revenue or tier-based
   cost control.
2. SaaS with subscription tiers — hosted workspaces with plan-dependent
   entitlements (data volume and AI usage).
3. Usage-based billing only — granular, but harder for users with ADHD to
   predict costs and adds metering complexity early.

## Decision

Second Brain is a **SaaS product with subscription tiers**.

- Each tenant (workspace) has a subscription tier and derived entitlements.
- The tier determines **data volume limits** (storage for notes and
  attachments) and may determine AI usage quotas and optional features.
- Entitlements are enforced server-side by the Python API and workers; the
  UI displays current usage and limits clearly and without pressure tactics.
- Quota limits are configuration per tier and can be overridden per tenant by
  an operator (audited).
- Exact plan names, prices, numeric limits, trial rules and the billing
  provider are product/launch decisions and must be recorded before public
  launch; they do not change this architecture.

## Consequences

- The API needs per-tenant usage accounting and quota checks for document and
  attachment writes and AI calls.
- Billing provider webhooks (or operator changes) must update the tenant's
  tier idempotently and audit the change.
- Downgrades must not silently delete data; see
  [ADR 0004](0004-unlimited-data-retention.md).
- Self-hosting is not a primary product requirement, though the MIT license
  permits forks and self-hosted deployments.

## Verification

- Tests assert tier entitlements and quota enforcement for uploads, document
  creation and AI calls, including clear over-quota errors.
- Tests assert tier changes from billing events are idempotent and audited.
- Launch checklist confirms final plans, prices, limits and billing provider
  are documented before public sign-up.
