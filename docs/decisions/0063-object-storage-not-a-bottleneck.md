# 0063 — Hetzner Object Storage is not a bottleneck at 50–100 users

- Status: Accepted
- Date: 2026-12-23
- Deciders: repository owner (kerk1v)

## Context

The paid plans (Pro 5 GiB, Team 50 GiB) store attachments in Hetzner Object
Storage (HEL1, one bucket per environment, all browser traffic proxied
through the Next.js BFF and the API per ADR 0058). Before pricing and
growth decisions, the owner asked how much of a bottleneck Hetzner Object
Storage could be at the projection of 50 paying users in 3 months and 100
in 6 months. The full calculations and sources are in
[../object-storage-bottleneck.md](../object-storage-bottleneck.md).

## Decision

- **Hetzner Object Storage is not a bottleneck at the 50–100 user
  projection with the current plans.** With the base case (80% Pro / 20%
  Team, full plan quotas) storage use is 0.752 TB at 50 users and 1.503 TB at
  100 users (worst case all-Team 100 users: 5.369 TB), against published
  limits of 100 TB and 50 million objects per bucket.
- **Request, session and bandwidth headroom is large.** Typical aggregate
  S3 usage stays in the low single-digit requests per second against 750
  requests/s per bucket and per source IP; boto3's default 10-connection
  pool per process is about 20 sessions against 256 TCP sessions per source
  IP; bandwidth only becomes binding in the pathological case of every Team
  user downloading their full quota in the same hour (~11.9 Gbit/s vs the
  10 Gbit/s bucket limit).
- **No infrastructure, storage-provider or plan-quota change is made on
  bottleneck grounds.** Stay on Hetzner Object Storage, keep one bucket per
  environment, and keep the current plan quotas and prices.
- **Watch application limits first.** Whole-file buffering in the API and
  Next.js BFF on single replicas (2 GiB API / 512 MiB web memory limits),
  in-memory ZIP export/import (ADR 0062), the boto3 connection pool, and the
  editor loading originals instead of previews are the constraints that bind
  before Hetzner's limits. Address those with streaming I/O, preview/resized
  editor images and pool tuning if monitoring shows pressure; re-evaluate
  storage when usage approaches thousands of active users, media-heavy
  workloads, the 100 TB bucket cap or per-bucket request/bandwidth limits.

## Consequences

- Pricing and capacity planning can treat object storage as a negligible
  performance factor and a small, predictable cost at the current scale
  (see [../pricing-cost-model.md](../pricing-cost-model.md)).
- The analysis document remains the detailed evidence; this ADR records the
  decision so future changes to storage or restrictions can point to a
  baseline.
- No code, manifests, quotas or configuration changed with this decision.

## Verification

- Figures were recomputed from Hetzner's published Object Storage limits
  (retrieved 2026-12-23), current plan quotas in
  `services/api/app/billing/plans.py`, the `secondbrain-test` deployment
  manifests, and latency measurements from the `spainip-k3s` node to
  `hel1.your-objectstorage.com`; the detailed tables are in
  [../object-storage-bottleneck.md](../object-storage-bottleneck.md).
