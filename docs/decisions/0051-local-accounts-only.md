# 0051 — Local accounts as the only identity system

- Status: Accepted; implemented
- Date: 2026-12-22
- Deciders: repository owner (kerk1v)

## Context

The codebase carried a second, optional hosted identity path alongside the
built-in local email/password accounts implemented in ADR 0039. No deployment
configured it, and maintaining it required a dedicated verification module,
a signed webhook module, extra settings, a second branch in the web and API
auth paths, external identity columns in Postgres, a third-party Python SDK
and a separate test suite. The owner asked to remove that integration and
keep user management local.

## Decision

- **One identity system: built-in local accounts.** Registration, login,
  email verification, password recovery, sessions, workspaces, memberships,
  invitations and the operator console are owned by the Python API and
  Postgres. `AUTH_MODE=local` is the production setting; `AUTH_MODE=dev`
  remains test-only and is rejected in production.
- **Sessions.** The API issues audience-scoped signed JWTs with a 8-hour
  default TTL; the Next.js BFF stores the token in an httpOnly, SameSite=Lax
  `sb_session` cookie and forwards it as a bearer token.
- **Removed integration.** The hosted-provider SDK, its verifier and webhook
  routes, provider-specific settings, web and API branches, UI component,
  locale key, tests and pyproject/lockfile dependencies are deleted.
- **Schema cleanup.** Migration `0016_remove_external_identity` drops the legacy
  external identity columns from `users` and `tenants`; the initial migration
  no longer creates them for fresh databases. No replacement column is added:
  local accounts are identified by their UUID and email address.
- **Documentation.** Architecture, account, security, deployment and decision
  documents describe local accounts as the only identity path.

## Consequences

- No external identity vendor, subprocessor, SDK or configuration surface is
  part of the authentication trust boundary.
- Social OAuth and managed MFA are not offered; adding them later would be an
  in-app feature with its own ADR, not a reinstated hosted integration.
- Existing accounts keep working because they are already local accounts; the
  dropped external identity columns held local/dev placeholder strings only.

## Verification

- Backend: `ruff check app tests migrations` clean; full `pytest` passes,
  including the updated auth/config tests, schema guard test for the removed
  external identity columns and revision `0016_remove_external_identity`.
- Web: `tsc --noEmit`, `eslint`, `vitest` and `next build` pass with no
  hosted-provider dependency or locale key.
- Repository grep for the removed provider name returns no matches in code or
  documentation except the cleanup migration that drops the legacy columns
  (the SQL column identifiers must be named to drop them).
