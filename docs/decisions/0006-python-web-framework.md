# 0006 — Python web framework: FastAPI

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Phase 1 needs the Python API skeleton: typed configuration, OpenAPI schema,
structured errors, async PostgreSQL access and testability. Open question: Q1.

## Options considered

1. FastAPI — mature async framework on Starlette/Pydantic, native OpenAPI
   generation, broad ecosystem and testing support.
2. Litestar — comparable feature set with a smaller ecosystem and fewer
   familiar examples.
3. Django/Flask — mature, but sync-first patterns and heavier or older
   conventions for a typed async JSON API.

## Decision

Use **FastAPI** with Pydantic v2 for the Python API.

## Consequences

- OpenAPI is generated from the app and consumed by the TypeScript client.
- Lifecycle, middleware and dependency injection follow FastAPI idioms.
- The team must keep Pydantic schemas explicit at the API boundary.

## Verification

- API tests exercise the app through FastAPI's test client against a real
  PostgreSQL database; CI runs the same suite.
