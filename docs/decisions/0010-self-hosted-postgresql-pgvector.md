# 0010 — Self-hosted PostgreSQL with pgvector for the test cluster

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Phase 1 needs PostgreSQL with pgvector, forced RLS and a separate runtime
database role. Open question: Q15.

## Options considered

1. Self-hosted PostgreSQL 16 + pgvector in the k3s cluster on a retained PVC.
2. Managed PostgreSQL with pgvector and PITR from a cloud provider.

## Decision

Run **self-hosted PostgreSQL 16 with the `pgvector` extension** in the
`secondbrain-test` namespace on `retained-local-path` storage, matching the
cluster's existing database patterns. Use two roles: the owner/superuser for
migrations and a `NOBYPASSRLS` runtime role for the API. Revisit managed
PostgreSQL before production if backup/PITR and operational burden justify it.

## Consequences

- The deployment carries its own PostgreSQL Stateful/Deployment, init script
  for the runtime role and extension, and backup procedure.
- Runtime connections use transaction-local `SET LOCAL` settings; the
  connection pooler (if introduced) must preserve transaction-local settings.
- The PVC uses the Retain reclaim policy and is kept on bundle removal.

## Verification

- Migration and workspace tests pass against this PostgreSQL instance.
- Runtime role is asserted non-owner and `NOBYPASSRLS` in schema tests.
- `readyz` checks database connectivity through the runtime role.
