# 0007 — Persistence tooling: SQLAlchemy 2 async and Alembic

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

The data model relies on PostgreSQL features: JSONB, `tsvector`, pgvector,
forced row-level security and composite foreign keys. Phase 1 needs
transaction-scoped tenant context (`SET LOCAL app.tenant_id`), migrations and
schema tests. Open question: Q2.

## Options considered

1. SQLAlchemy 2 async with asyncpg and Alembic — declarative models, explicit
   SQL where needed, mature migration tooling.
2. Raw SQL with a small migration runner — maximum control, more hand-written
   plumbing and easier drift between models and migrations.

## Decision

Use **SQLAlchemy 2 async (asyncpg) with Alembic** for migrations. RLS policies,
generated columns and composite constraints are expressed in explicit SQL
within Alembic migrations; SQLAlchemy models mirror them for queries.

## Consequences

- Runtime queries use the non-owner application role; migrations use the
  owner/migration role.
- Tenant-scoped transactions set `app.tenant_id` and `app.user_id` with
  `set_config(..., true)` inside the same transaction as the queries.
- Tests run against real PostgreSQL with pgvector, never a mocked database.

## Verification

- Migration suite applies all migrations to an empty database, checks the
  schema guard for forced RLS and exercises tenant isolation.
