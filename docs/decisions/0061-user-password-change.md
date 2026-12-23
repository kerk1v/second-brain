# 0061 — Users can change their own password

- Status: Accepted; implemented
- Date: 2026-12-23
- Deciders: repository owner (kerk1v)

## Context

Local email/password accounts had registration, sign-in and email-based
password recovery, but no in-app way for a signed-in user to change their
password. Sessions are stateless HS256 JWTs valid for eight hours, so a
password change or reset would otherwise leave previously issued tokens
usable until they expired.

## Decision

- **Authenticated change endpoint.** `POST /v1/auth/change-password` requires
  a valid session (`get_principal`) and a JSON body with `current_password`
  and `new_password`. It validates the new password against the configured
  minimum length (`422 weak-password`), rejects a new password identical to
  the current one (`422 password-unchanged`), verifies the current password
  (`400 invalid-current-password`), then updates the scrypt hash, clears
  failed-login counters and lockout, invalidates unused password-reset
  tokens, and records `user.password_changed` in the audit log. It returns a
  fresh `SessionResponse` so the caller's own session continues seamlessly.
- **Passwords stay local.** No external identity provider is involved; the
  endpoint lives in the local account router and is disabled when local auth
  is not enabled.
- **Earlier sessions are invalidated.** Migration `0022_user_password_changed`
  adds `users.password_changed_at`. Session tokens carry a short opaque `pv`
  claim derived from the stored password hash, and the API checks it on every
  request once a password has been changed. Changing the password (or
  completing an email reset, which also sets `password_changed_at`) therefore
  invalidates every token issued before the change, even one issued in the
  same second. Tokens issued after the change carry the new fingerprint.
- **BFF action refreshes the cookie.** `/api/auth/local/[action]` gains a
  `change-password` action that requires the existing `sb_session` cookie,
  forwards it as a bearer token to the API, and replaces the cookie with the
  new session token returned by the API. A request without a session receives
  `401` before any upstream call.
- **Settings UI.** Settings includes a Password panel with current password,
  new password and confirmation fields, client-side length/match/same-password
  checks, server error mapping (`invalid-current-password`, `weak-password`)
  and a visible success status. Field help explains that other sessions are
  signed out and points to email recovery for forgotten passwords. New text
  is translated in all ten languages.

## Consequences

- Signed-in users can rotate their password without signing out or using
  email recovery.
- A stolen or shared session token stops working as soon as the account
  owner changes the password; the user's current browser receives a new token
  via the BFF cookie.
- Existing local tokens issued before the migration carry no `pv` claim; they
  stay valid until the user changes/resets the password (then rejected) or
  they expire. Deploy does not force a global sign-out.
- Password reset by email now also invalidates existing sessions, which is a
  deliberate security improvement.

## Verification

- Backend tests: change-password requires a session; wrong current password,
  unchanged password, weak password and missing fields are rejected without
  changing the hash; a valid change returns a different session token, old
  tokens get `401`, only the new password logs in, an audit event is recorded,
  and an email reset invalidates earlier sessions too. Schema guard asserts
  migration `0022_user_password_changed` and the new users column.
- Web tests: PasswordPanel posts the two fields to
  `/api/auth/local/change-password`, clears the form and shows the status;
  confirmation/length/same-password checks block the request; an incorrect
  current password maps to a translated alert. BFF route tests assert the
  session token is forwarded, the cookie is refreshed, and an anonymous
  request is rejected without calling the API. i18n key parity covers all ten
  languages.
- Full API `ruff`/`pytest`, web `tsc`/`eslint`/`vitest`/`build`; live check on
  `secondbrain-test`.
