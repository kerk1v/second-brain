# 0039 — Account layer implementation: built-in password accounts, SMTP e-mail, members, operator console and plan limits

- Status: Accepted; implemented and deployed to the test cluster
- Date: 2026-12-21
- Deciders: repository owner (kerk1v)

## Context

ADR [0038](0038-saas-account-layer.md) recorded the account-layer decisions
assuming Clerk would provide registration, password recovery and organizations.
No Clerk instance or credentials exist in this environment, while the owner
provided an SMTP mail server (mailcow at `mail.spainip.es`, mailbox
`secondbrain@conxtor.com`) and asked to implement the account layer and keep
the operator account (`volker@kerkhoff.es`) credentials in a local file. A
working account layer was therefore implemented with app-owned password
accounts and e-mail delivery; Clerk mode remains supported in code as an
alternative identity backend.

## Decisions

- **Built-in local accounts (`AUTH_MODE=local`).** Registration, sign-in,
  e-mail verification and password recovery are implemented in the API with
  scrypt password hashes (`hashlib.scrypt`, per-user salt) and single-use,
  hashed e-mail tokens (24 h verification, 1 h reset). Passwords require at
  least 10 characters. Sign-in locks an account for 15 minutes after 5 failed
  attempts (configurable). Sessions reuse the existing signed session token
  (`dev_session_secret`/JWT) so the web session cookie and API auth path are
  unchanged; `dev` auth stays test-only.
- **Transactional e-mail via SMTP.** The API sends verification, password
  reset and invitation e-mails through a configurable SMTP server
  (`SMTP_HOST`, `SMTP_PORT`, `SMTP_STARTTLS`, `SMTP_USERNAME`,
  `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_FROM_NAME`). When SMTP is not configured
  a recording sender is used (tests/dev). In the test deployment this points
  at `mail.spainip.es:587` with the mailbox `secondbrain@conxtor.com`; the
  credentials are sealed in `secondbrain-accounts`.
- **Workspace members and invitations.** `/v1/workspaces/{tenant}/members`
  (list), `/members/{user_id}` (role change, removal) and
  `/invitations` (create/list/revoke) plus public `/v1/invitations/{token}`
  and `/accept`. Invitations are e-mailed with a 7-day token and must be
  accepted by a signed-in user with the invited address. Owner/admin rules
  apply: admins cannot modify or remove owners; the last owner cannot be
  demoted or removed; users cannot remove themselves; removal sets the
  membership status to `removed`. All changes write `audit_events`.
- **Operator console (global admin).** Users have an app-owned `is_operator`
  flag (not a tenant role). Operators reach `/v1/admin` and the `/admin`
  console: list workspaces with plan, subscription status, entitlements and
  usage (members, notes, storage); change plan/status/trial dates and limit
  overrides; list users; disable/enable accounts and grant/revoke operator;
  read the audit log. Operators cannot disable or demote themselves. Operator
  queries use an explicit transaction-local `app.operator` flag through
  operator RLS policies; the console shows metadata only, never note content.
- **Operator bootstrap and credentials.** At startup, when
  `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` are set, the API
  creates or updates that user as a verified operator with a personal
  workspace (idempotent, password rotated from the secret when changed). In
  the test deployment these are `volker@kerkhoff.es` and a generated password
  sealed in `secondbrain-accounts`; the human-readable credentials are kept
  only in the owner's local `.local/admin-credentials.txt` (gitignored, mode
  600), never in git.
- **Plans and quotas (engine implemented, billing not yet).** Plans Free,
  Pro and Team are defined in `app/billing/plans.py` with limits for members,
  documents and storage; per-tenant overrides live in `tenants.settings`
  (`plan`, `subscription_status`, `trial_ends_at`, `feature_overrides`).
  Server-side enforcement: document create/capture reject over-limit writes
  with `403 plan-limit-reached`; attachment presign uses the plan storage
  quota; invitations/acceptance check the member limit. Downgrades never
  delete data. Stripe Checkout, Customer Portal and webhook integration
  remain pending until Stripe credentials and final prices exist.
- **Audit log.** `audit_events` records auth and account events
  (`user.registered`, `user.password_reset`, `user.email_verified`),
  membership events, invitation events and operator actions; it is append-only
  by convention, tenant-isolated by RLS and readable by operators via the
  operator flag.

## Consequences

- The test deployment now runs `AUTH_MODE=local`: the old open dev sign-in is
  disabled; real users register with e-mail and password and receive
  verification/reset e-mails from the configured mail server. Clerk remains an
  alternative mode for when credentials are provided, but the app-owned
  account layer is the working implementation.
- Existing dev-mode accounts without a password cannot sign in under local
  mode; the operator account is bootstrapped from deployment secrets.
- A new sealed secret `secondbrain-accounts` holds SMTP and admin bootstrap
  credentials; rotating the admin password requires resealing and restarting
  the API.
- Stripe billing (Checkout, Portal, webhooks), Clerk production setup, legal
  pages and break-glass content access are still to be completed (Phase 6).

## Verification

- Backend: `ruff check app tests migrations` clean; full pytest 137 passed,
  including 5 new tests (registration/verification/login/validation, lockout
  and password reset, members/invitations/roles/limits, operator bootstrap and
  console, document/storage plan limits).
- Web: `tsc --noEmit` clean, `eslint` clean, vitest 29 files / 132 tests
  (local auth forms, BFF cookie route, Members panel, admin console);
  production build includes `/sign-up`, `/forgot-password`, `/reset-password`,
  `/verify-email`, `/invite`, `/admin`, `/api/auth/local/[action]`.
- Live on `secondbrain-test`: migration `0009_phase6_accounts` applied,
  operator bootstrap created `volker@kerkhoff.es` (verified, operator, personal
  workspace); sign-in page shows the local form; admin login and `/admin`
  console work; forgot-password returns 200 and SMTP delivery from the API pod
  to the mailcow server succeeds (test send returned OK); registration,
  login, Team plan upgrade, invitation create/list/revoke, member listing,
  plan restore and operator user disable all verified against the live API.
