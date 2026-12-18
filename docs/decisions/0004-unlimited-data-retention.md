# 0004 — Unlimited data retention with tier-based volume limits

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Users with ADHD benefit from trusting that notes and history are still there
when they return. Automatic pruning of old versions, attachments or notes
would remove that safety net and add complexity. At the same time, a SaaS
product must bound infrastructure cost per workspace.

Open question: Q23 (Data retention periods).

## Options considered

1. Time- or count-bounded retention (for example prune old versions and
   audit events) — bounds cost, but risks losing content users expected to
   keep.
2. Unlimited retention for active workspaces, with data volume controlled by
   subscription tiers and price — predictable for users, cost controlled by
   quotas.
3. Unlimited retention with no limits — unacceptable cost risk for SaaS.

## Decision

**Unlimited data retention for active workspaces, with data volume governed
by subscription tiers.**

- While a workspace exists, its data is retained indefinitely with no
  automatic age- or count-based deletion. This covers documents, document
  versions, attachments and previews, links, chunks and embeddings, tags,
  and audit events.
- When SaaS launches, **data volume depends on the subscription tier and
  price** (see [ADR 0003](0003-saas-subscription-tiers.md)). Tier limits
  control storage and may control AI usage; they do not expire or delete
  existing data.
- User-initiated deletion still works: deleting a document, attachment or
  workspace starts the normal soft-delete grace window and purge workflow.
  "Unlimited retention" means no forced expiry of data the user keeps, not a
  barrier to deletion requests.
- Workspace deletion and account deletion purge all tenant data across
  Postgres, S3, search, vectors, realtime and job stores, as already designed.
- Downgrading or lapsing a subscription must not silently delete retained
  data. A workspace over its new tier limit enters an over-quota state
  (for example new uploads or writes are blocked with a clear upgrade
  message) while existing data stays accessible and exportable; final
  over-quota policy is documented before launch.
- Operational telemetry (traces, metrics, logs) is not workspace content and
  keeps its own per-environment retention settings.

## Consequences

- No content-pruning jobs are needed; storage usage grows over time and must
  be monitored per tenant.
- Usage accounting, storage quotas and over-quota UX become launch
  requirements tied to subscription tiers.
- Backups and exports grow with tenant data; backup retention is an
  operational policy and must not become an unintended content-deletion path.
- The privacy design must explain that data is kept until the user deletes
  it, and document export/deletion rights clearly.

## Verification

- Tests assert no scheduled job prunes documents, versions, attachments,
  chunks or audit events for an active tenant.
- Quota tests assert tier limits reject new writes/uploads with a clear error
  without deleting existing data.
- Deletion tests assert user-initiated purge removes data from all stores.
- Launch checklist confirms tier volume limits, over-quota policy and privacy
  documentation are published before SaaS launch.
