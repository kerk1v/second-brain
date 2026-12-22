# 0052 — Google and Apple sign-in for local accounts (post-MVP)

- Status: Proposed; post-MVP; not implemented
- Date: 2026-12-22
- Deciders: repository owner (kerk1v)

## Context

Local email/password accounts are the only identity system (ADR
[0051](0051-local-accounts-only.md)), and the owner recorded social sign-in
with Google and Apple as a feature to implement after the MVP. Users should be
able to register and log in with either provider without reintroducing a
hosted identity vendor, while keeping the local user, workspace, membership,
session, operator and billing models unchanged.

## Proposed decision

- **In-app OIDC.** The Python API owns the OAuth 2.0 authorization-code flow
  for `google` and `apple`: one-time server-side state, nonce, PKCE `S256`
  for Google, Apple `response_mode=form_post` with an ES256 client-secret
  JWT, ID-token signature/issuer/audience/nonce validation against cached
  provider JWKS. Provider secrets live in the API deployment secret
  (`secondbrain-oauth`); the browser never sees them or provider tokens.
- **Local accounts remain canonical.** New `user_identities`
  (`user_id`, `provider`, `provider_subject` unique per provider,
  `provider_email`, flags, timestamps) and short-lived `oauth_states` tables;
  a social first sign-in creates the same local user, personal workspace and
  owner membership as password registration. `users.password_hash` stays
  nullable for social-only accounts, and password reset lets them set one.
- **Linking.** Existing `(provider, subject)` signs in; a new subject creates
  an account when signup is allowed and the provider email is verified; an
  existing local user is auto-linked only when both the provider and the
  local account have a verified email, otherwise the user must sign in with
  the existing method and link from Settings. Disconnecting the last sign-in
  method is rejected.
- **Sessions unchanged.** The API issues the existing session JWT; the
  Next.js BFF sets the same httpOnly `sb_session` cookie and redirects to
  `/app`. Sign-in/sign-up pages show provider buttons only when configured;
  Settings gains sign-in-methods management; all strings and legal/privacy
  text (subprocessors, Apple private relay email) are updated in ten locales.
- **Apple specifics.** Requires the owner's paid Apple Developer account and
  Services ID with verified domain/return URL; capture the name only returned
  on first authorization; treat private relay addresses as verified email;
  no provider tokens stored unless Apple revocation is chosen.

Full how-to, provider configuration, data model, flow, tests and open
questions: [post-launch-improvements.md](../post-launch-improvements.md#2-google-and-apple-sign-in-for-local-accounts).

## Consequences

- Google and Apple become authentication subprocessors; privacy policy,
  subprocessor list and terms need updating before enabling them.
- Two new external dependencies (provider endpoints, Apple Developer fee) and
  configuration per environment; no hosted auth vendor or SDK dependency.
- No change to tenant RLS, sessions, roles, operator access or billing.

## Verification (when implemented)

- Backend tests with fake OIDC fixtures: register/sign-in for both providers,
  Apple form-post callback, token validation failures, state replay/expiry,
  PKCE, first-time Apple name, private relay email, linking and
  last-sign-in-method rules, signup-disabled, audit rows.
- Web tests for provider buttons, BFF start/callback cookie flow, Settings
  connect/disconnect, ten-locale parity and accessibility.
- Live verification on `secondbrain-test` with a Google test client and an
  Apple Services ID once owner credentials exist.
