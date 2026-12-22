# 0038 — SaaS account layer: registration, member management, operator console, billing and email

- Status: Accepted; implemented via ADR 0039 (local accounts), ADR 0040 (plan catalog) and ADR 0041 (Stripe Billing); optional Clerk production setup remains unconfigured
- Date: 2026-12-21
- Deciders: repository owner (kerk1v)

## Context: why these are missing

The user asked why user registration, subscription payments, user management,
a global admin user and password recovery are not implemented yet. They are
real gaps, and the reasons are recorded here so the docs stop implying they
exist:

- **Identity was delegated to Clerk from the start.** The architecture chose
  Clerk for sign-in, registration, password recovery, MFA and organization
  membership (README tech stack, `docs/multi-tenancy.md`, `docs/security-privacy.md`).
  The Python API verifies Clerk JWTs and the webhook handler syncs users,
  organizations and memberships (covered by tests with generated keys), but
  no real Clerk tenant/credentials exist in this environment, so the test
  deployment runs `AUTH_MODE=dev` with an open e-mail sign-in. Clerk's hosted
  pages were therefore never wired into the web app, and no custom SMTP,
  verification, password-reset or invitation flow has been exercised.
- **Workspace and member management was assumed to live in Clerk
  Organizations.** The `memberships` table and roles exist, but there are no
  API endpoints or UI for creating workspaces, inviting or removing members,
  changing roles, or transferring ownership; only the `/v1/me` read endpoint
  exists. The integration assumed Clerk's own admin UI.
- **Global operator/admin was never in a phase.** Authorization is strictly
  tenant-scoped by design (forced RLS, tenant roles owner/admin/member/viewer).
  `docs/security-privacy.md` lists support/operator access, audited
  time-bounded access and break-glass procedures as launch requirements, and
  `docs/multi-tenancy.md` describes suspend/rename operator actions, but no
  operator identity, console or cross-tenant API exists, and the `audit_events`
  table described in `docs/data-model.md` is not implemented.
- **Billing was explicitly deferred.** ADR [0003](0003-saas-subscription-tiers.md)
  decided SaaS with subscription tiers but deferred plans, prices, limits and
  the billing provider to "before public launch"; the roadmap placed this in
  Phase 6 (Hardening). At the time of writing Phase 6 had not started, so no
  Stripe integration, plan catalog, entitlement checks or quota enforcement
  existed (implemented later in ADRs 0039–0041).
- **Phases 1–5 built the knowledge product.** They delivered documents,
  editor, capture, search, realtime, graph and the AI assistant for existing
  test workspaces, leaving the commercial/account layer for Phase 6.

These are now recorded as the **account layer** workstream in Phase 6 (see
[account-and-billing.md](../account-and-billing.md) and
[roadmap.md](../roadmap.md#phase-6--hardening-mobile-and-operations)).

## Decisions

- **Identity and registration: Clerk handles accounts.** Sign-up, sign-in,
  password recovery, e-mail verification, MFA and social OAuth are provided by
  Clerk; the web app uses Clerk's components/hosted pages in Clerk mode. The
  API keeps validating Clerk JWTs and syncing users/organizations/memberships
  through the existing webhook handler. `AUTH_MODE=dev` remains test-only and
  is rejected in production. No self-hosted password store is added.
- **Workspaces and membership: Clerk Organizations as source of truth with an
  in-app member UI.** Workspaces map to Clerk Organizations; creation and
  invitations happen through Clerk. The app adds a Members settings page that
  calls the Clerk Backend API through the Next.js BFF (server-side secret,
  never exposed to the browser) for listing members, inviting by e-mail,
  changing roles and removing members; the existing webhook sync mirrors
  changes into `memberships` and `tenants`. At least one owner per workspace
  is enforced; role changes follow the owner/admin/member/viewer matrix
  (admins cannot modify owners).
- **Global operator: app-owned operator flag with an `/admin` console,
  metadata only by default.** An app-owned operator capability (not a tenant
  role) lets a small set of accounts access an `/admin` console to list
  tenants and users, view usage, quotas and subscription state, change
  plans/quotas, toggle feature flags and deactivate accounts. Operators do not
  read note content or attachments routinely; content access requires an
  explicit, time-limited, audited break-glass action. All operator actions
  are written to `audit_events` (new table, RLS-exempt but append-only and
  access-controlled).
- **Billing: Stripe Billing subscriptions.** Stripe Checkout and the Stripe
  Customer Portal are embedded/redirected from the web app through the Next.js
  BFF; Stripe webhooks update tenant subscription state idempotently and are
  audited. Stripe Tax (or equivalent configured tax handling) covers VAT;
  invoices/receipts come from Stripe. Operator overrides remain possible and
  audited. Secrets (`STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`,
  `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY`) are deployment secrets, never
  committed.
- **Plans: Free + Pro + Team, monthly with optional yearly, 14-day Pro trial
  without card.** Free has small limits and local features only; Pro is for
  individuals; Team adds shared workspaces, member management and larger
  limits. Exact prices and numeric limits live in a versioned config file and
  are finalized before launch; the engine and tests do not depend on the
  numbers. Entitlements are derived from the plan and enforced server-side
  for documents, attachments, members and optional AI defaults. Downgrades
  never delete data: over-quota writes are rejected with a clear message.
- **E-mail: Clerk sends verification and password-reset e-mails through the
  owner's own SMTP/IMAP mail server** (custom SMTP configured in Clerk). The
  app uses the same mail server (or a transactional provider later) for
  product e-mails such as invitations, receipts and notifications; no
  third-party e-mail provider is adopted now.

## Implementation outline (implemented via ADR 0039; optional Clerk production setup remains unconfigured)

1. **Clerk production setup:** real Clerk instance, application keys and
   publishable key in web and API secrets, JWT template/audience, webhook
   endpoint with signing secret, custom SMTP to the owner's mail server,
   enable email/password + verification + password recovery + MFA/OAuth as
   chosen in Clerk, switch `AUTH_MODE=clerk` in a production namespace and
   verify sign-up → personal workspace → sign-in → password reset → invite →
   membership sync end to end. Keep the dev-auth path for tests only.
2. **Member management:** API endpoints for members and invitations (owner/
   admin) backed by the Clerk Backend API, BFF routes, Members page in
   Settings, tests for role rules, last-owner protection and webhook sync.
3. **Operator console:** `operators`/`is_operator` model, `/v1/admin` API
   (tenant list, user list, usage/quota view, plan/quota override, feature
   flags, deactivate, audit log), `/app/admin` UI, `audit_events` migration
   with forced RLS or restricted role, break-glass flow with expiry and audit,
   tests proving operators cannot read note bodies without break-glass.
4. **Plans and entitlements:** plan catalog config (`free`, `pro`, `team`)
   with limits, `tenants.subscription_tier`, `subscription_status`,
   `trial_ends_at`, Stripe customer/subscription ids, entitlement service and
   server-side quota enforcement on document/attachment writes and member
   counts, usage display in Settings, tests for limits and downgrade
   behaviour.
5. **Stripe integration:** products/prices, Checkout session and Customer
   Portal BFF routes (authenticated owner/admin), `/webhooks/stripe` with
   signature verification and idempotent handling of subscription
   created/updated/deleted/invoice events, trial start/end, audit rows,
   operator override path, tests using Stripe test fixtures/fake transport.
6. **E-mail and onboarding:** Clerk invitation and reset e-mails through the
   configured SMTP, first-run workspace creation (org creation) flow, copy
   for Free/Pro/Team and quota messages in English and Spanish, GDPR/legal
   pages listed with the launch checklist.

## Consequences

- Until this workstream is implemented, the product is usable only on the
  test deployment with dev auth and manually seeded workspaces; it cannot
  onboard real users, take payments or be operated safely across tenants.
- Clerk and Stripe add vendor dependencies and recurring cost; secrets and
  webhook endpoints must be configured per environment.
- Operator capability introduces a cross-tenant role that must stay outside
  tenant RLS paths and be protected by explicit authorization, audit logging
  and tests.
- Quota enforcement can reject writes for over-quota workspaces without
  deleting data (ADR [0004](0004-unlimited-data-retention.md)).
- New terms/legal pages and billing disclosures are needed before launch.

## Verification

Decisions only; no code is implemented by this ADR. Implementation must add
tests for auth flows (JWT, webhook sync, password reset via Clerk), membership
management and last-owner rule, operator authorization and audit/break-glass,
plan entitlements and quota enforcement, Stripe webhook idempotency and
signature checks, and e-mail flow configuration. Live Clerk/Stripe calls
require owner-provided credentials and are verified in a production-like
environment before launch.
