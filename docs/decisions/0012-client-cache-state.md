# 0012 — Client cache and state: TanStack Query

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

The web app needs client-side data fetching, mutations and eventually
optimistic updates and offline persistence. Open question: Q21.

## Options considered

1. TanStack Query — explicit cache keys, mutations, retries and invalidation;
   supports persistence and optimistic updates for later phases.
2. SWR — smaller, less built-in mutation/state tooling.
3. Server Components only — fine for reads, but not enough for interactive
   CRUD, optimistic updates and offline.

## Decision

Use **TanStack Query** for client-side cache and mutation state, with Server
Components for initial page loads where appropriate. All query keys include
the active tenant ID and user ID; caches are cleared or partitioned on
workspace switch.

## Consequences

- The web app wraps the session shell in a `QueryClientProvider`.
- The provider is configured with conservative retries and explicit
  invalidation after mutations.
- Offline persistence for TanStack Query is a phase 2 design item, not enabled
  implicitly.

## Verification

- Component tests cover workspace-scoped query keys and cache reset/switch
  behavior.
