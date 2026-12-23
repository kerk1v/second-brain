# 0056 — One account per email address

- Status: Accepted; implemented (migration `0021_user_email_unique`)
- Date: 2026-12-23
- Deciders: repository owner (kerk1v)

## Context

Registration rejected only emails belonging to non-deleted users
(`deleted_at is null`), and `users` had only a non-unique index on
`lower(email)`. A disabled (soft-deleted) account could therefore be
registered again, creating several user rows for the same address with their
own personal workspaces and billing rows (for example three
`secondbrain@conxtor.com` rows). Concurrent registrations with the same email
could also race past the application-level check.

## Decision

- **Database uniqueness.** Migration `0021_user_email_unique` replaces the
  non-unique `users_email_lower_idx` with the unique index
  `users_email_lower_unique_idx` on `lower(email)`, so email identity is
  case-insensitive and enforced by PostgreSQL. The migration refuses to run
  with an explicit error if duplicate emails still exist.
- **Registration.** `POST /v1/auth/register` looks up any existing user with
  that email (including disabled/soft-deleted accounts) and returns
  `409 email-in-use`; a unique violation from a concurrent registration is
  also mapped to `409 email-in-use`. Existing disabled accounts are not
  re-registered; they are managed (reactivated) by an operator instead.
- **Dev auth and startup paths.** `POST /v1/dev/session` finds accounts by
  email regardless of status and refuses disabled ones with
  `403 account-disabled` instead of inserting a duplicate. Operator
  bootstrap and dev seeding look up any row by lower-case email and revive a
  soft-deleted row rather than inserting a second one.
- **Cleanup.** The test namespace was cleaned with a one-off SQL transaction:
  empty duplicate workspaces were removed (leaving the operator's oldest
  workspace) and the two later duplicate user rows for
  `secondbrain@conxtor.com` were hard-deleted (the earliest row is kept,
  soft-deleted).

## Consequences

- An email address identifies at most one account for life; disabling an
  account blocks re-registration on that address. Operators can reactivate the
  account or the owner can use password recovery.
- Duplicate email rows can no longer be created through any API path or
  directly in the database.
- New registrations remain single-workspace (Personal) with one billing row.

## Verification

- Backend `tests/test_phase6_accounts.py::test_email_registration_is_unique_even_after_account_is_disabled`:
  register, disable the account as operator, re-register the same email in
  lower and upper case (both `409 email-in-use`), assert the unique index
  exists and a direct duplicate insert fails with an integrity error.
- Schema guard expects revision `0021_user_email_unique`; full API
  `ruff`/`pytest`, web checks and live verification on `secondbrain-test`.
