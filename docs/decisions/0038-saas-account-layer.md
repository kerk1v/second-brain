# 0038 — SaaS account layer: registration, member management, operator console, billing and email

- Status: Accepted; implemented via ADR 0039 (local accounts), ADR 0040 (plan catalog) and ADR 0041 (Stripe Billing). The identity approach is settled by ADR 0051: local accounts only.
- Date: 2026-12-21
- Deciders: repository owner (kerk1v)

## Context: why these were missing

The user asked why user registration, subscription payments, user management,
a global admin user and password recovery were not implemented yet. They were
real gaps in Phases 1–5, which built the knowledge product for existing test
workspaces and left the account layer to Phase 6:

- **No self-service identity in the application.** Early phases relied on a
  dev sign-in path and had no registration, password recovery or e-mail
  verification in the product.
- **No workspace or member management UI/API.** The `memberships` table and
  roles existed, but there were no endpoints or UI for inviting or removing
  members, changing roles, or handling invitations; only `/v1/me` existed.
- **No global operator/admin.** Authorization is strictly tenant-scoped by
  design (forced RLS, tenant roles owner/admin/member/viewer). Support and
  operator access, break-glass procedures and an `audit_events` table were
  launch requirements but not implemented.
- **Billing was explicitly deferred.** ADR [0003](0003-saas-subscription-tiers.md)
  decided SaaS with subscription tiers but deferred plans, prices, limits and
  the billing provider to "before public launch"; the roadmap placed this in
  Phase 6.

These are now recorded as the **account layer** workstream in Phase 6 (see
[account-and-billing.md](../account-and-billing.md) and
[roadmap.md](../roadmap.md#phase-6--hardening-mobile-and-operations)).

## Decisions

- **Identity and registration: built-in local accounts.** Sign-up, sign-in,
  password recovery and e-mail verification are implemented in the API with
  scrypt password hashes, hashed single-use tokens and SMTP e-mail. Sessions
  are API-issued, audience-scoped JWTs held in an httpOnly cookie. No external
  identity provider is used; `AUTH_MODE=dev` remains test-only and is rejected
  in production. See ADRs [0039](0039-account-layer-local-auth-implementation.md)
  and [0051](0051-local-accounts-only.md).
- **Workspaces and membership: app-owned with an in-app member UI.**
  Workspaces live in Postgres; registration creates a personal workspace with
  an owner membership. A Members settings page lets owner/admin list members,
  invite by e-mail, change roles and remove members. At least one owner per
  workspace is enforced; role changes follow the owner/admin/member/viewer
  matrix (admins cannot modify owners).
- **Global operator: app-owned operator flag with an `/admin` console,
  metadata only by default.** An app-owned operator capability (not a tenant
  role) lets a small set of accounts access an `/admin` console to list
  tenants and users, view usage, quotas and subscription state, change
  plans/quotas, toggle feature flags and deactivate accounts. Operators do
  not read note content or attachments routinely; content access requires an
  explicit, time-limited, audited break-glass action. All operator actions
  are written to `audit_events`.
- **Billing: Stripe Billing subscriptions.** Stripe Checkout and the Stripe
  Customer Portal are embedded/redirected from the web app through the Next.js
  BFF; Stripe webhooks update tenant subscription state idempotently and are
  audited. Stripe Tax (or equivalent configured tax handling) covers VAT;
  invoices/receipts come from Stripe. Operator overrides remain possible and
  audited. Secrets (`STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`) are
  deployment secrets, never committed.
- **Plans: Free + Pro + Team, monthly with optional yearly, 14-day Pro trial
  without card.** Free has small limits and local features only; Pro is for
  individuals; Team adds shared workspaces, member management and larger
  limits. Exact prices and numeric limits live in the plan catalog and are
  manageable by operators; entitlement checks are server-side for documents,
  attachments, members and optional AI defaults. Downgrades never delete data:
  over-quota writes are rejected with a clear message.
- **E-mail: the API sends verification, password-reset and invitation e-mails
  through the owner's own SMTP/IMAP mail server.** No third-party e-mail
  provider is adopted now.

## Implementation outline (implemented via ADR 0039; account layer live on the test deployment)

1. **Local account setup:** registration, login, e-mail verification,
   password recovery, session cookie, operator bootstrap and SMTP e-mail.
2. **Member management:** API endpoints for members and invitations (owner/
   admin), BFF routes, Members page in Settings, tests for role rules and
   last-owner protection.
3. **Operator console:** `is_operator` flag, `/v1/admin` API (tenant list,
   user list, usage/quota view, plan/quota override, feature flags,
   deactivate, audit log), `/admin` UI, `audit_events` migration, break-glass
   flow with expiry and audit.
4. **Plans and entitlements:** plan catalog (`free`, `pro`, `team`) with
   limits, tenant subscription fields, entitlement service and server-side
   quota enforcement on document/attachment writes and member counts, usage
   display in Settings.
5. **Stripe integration:** Checkout Session and Customer Portal BFF routes
   (authenticated owner/admin), `/webhooks/stripe` with signature verification
   and idempotent handling, trial start/end, audit rows, operator override
   path, tests using a fake transport.
6. **E-mail and onboarding:** verification, reset and invitation e-mails
   through the configured SMTP server, first-run workspace creation flow, copy
   for Free/Pro/Team and quota messages across the supported locales, legal
   pages in the launch checklist.

## Consequences

- The product can onboard real users, manage workspaces and take payments on
  the test deployment; no third-party identity vendor is part of the trust
  boundary.
- Stripe adds a vendor dependency and recurring cost; secrets and webhook
  endpoints must be configured per environment.
- Operator capability introduces a cross-tenant role that must stay outside
  tenant RLS paths and be protected by explicit authorization, audit logging
  and tests.
- Quota enforcement can reject writes for over-quota workspaces without
  deleting data (ADR [0004](0004-unlimited-data-retention.md)).
- New terms/legal pages and billing disclosures are needed before launch.

## Verification

Implemented by ADR 0039 and verified with backend tests for auth flows,
membership management and the last-owner rule, operator authorization,
audit/break-glass, plan entitlements and quota enforcement, Stripe webhook
idempotency and signature checks, and e-mail delivery configuration. Live
Stripe calls require owner-provided credentials and are verified in a
production-like environment before launch.
