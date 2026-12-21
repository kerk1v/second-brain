# Accounts, workspaces, operators and billing

**Status:** Decisions recorded in ADR [0038](decisions/0038-saas-account-layer.md)
(2026-12-21); **not implemented**. This page describes the designed account
layer that the test deployment currently lacks. Today the app has tenant-scoped
roles and a Clerk webhook sync, but it runs with `AUTH_MODE=dev`, has no
self-service registration, no member-management API/UI, no global operator
console, no Stripe integration and no plan/quota enforcement.

## Why it is missing

- Registration, login and password recovery were delegated to Clerk from the
  start; no real Clerk instance exists here, so only a dev sign-in is wired.
- Workspace creation, invitations and role changes were assumed to be done in
  Clerk Organizations; the app only exposes `/v1/me`.
- A global operator/admin was never part of Phases 1–5; the design has only
  tenant roles (`owner`, `admin`, `member`, `viewer`) and tenant-scoped RLS.
- Billing was deferred by ADR [0003](decisions/0003-saas-subscription-tiers.md)
  to "before public launch" and placed in Phase 6.

## Identity and registration (Clerk)

- **Sign-up / sign-in / password recovery / verification / MFA / OAuth:**
  Clerk. The web app uses Clerk's components or hosted pages when
  `AUTH_MODE=clerk`; the test deployment keeps `AUTH_MODE=dev` and must never
  be used for real users.
- **JWT:** the API validates Clerk session tokens with the configured
  issuer/JWKS/audience (`API_JWT_AUDIENCE` / `CLERK_JWT_TEMPLATE`) and reads
  the user id, e-mail, name and active organization.
- **Webhook sync:** `POST /webhooks/clerk` (Svix verification, idempotent)
  already mirrors `user.*`, `organization.*` and `organizationMembership.*`
  events into `users`, `tenants` and `memberships`. It stays the path that
  keeps memberships current.
- **Custom SMTP:** Clerk sends verification and password-reset e-mails via the
  owner's SMTP/IMAP mail server configured in Clerk; no third-party e-mail
  provider is introduced now.
- **Onboarding:** first sign-in without a workspace shows the existing
  "no workspace" notice; the Flow adds workspace creation (Clerk Organization)
  and a link to accept pending invitations.

## Workspaces and members (Clerk Organizations + in-app UI)

- Each Clerk Organization maps to a tenant/workspace; the tenant owner is the
  organization owner. Creation and invitations are issued through Clerk.
- The app adds a **Members** settings page (visible to all members as a
  read-only list; management for owner/admin) that calls the Clerk Backend
  API through the Next.js BFF (Clerk secret key stays server-side):
  - list members with roles and status,
  - invite by e-mail with a role,
  - change a member's role (admins cannot change owners),
  - remove a member (cannot remove the last owner),
  - transfer ownership (owner only).
- Role mapping: Clerk org `admin` → `admin`, member → `member`; the app-level
  `viewer` role is stored in the mirrored membership and can be assigned by
  owner/admin from the Members page (Clerk role carries the identity, the app
  role carries viewer restrictions as today).
- All changes are confirmed by the existing webhook sync; the UI refreshes
  after the Clerk call and does not write `memberships` directly.

## Global operator (cross-tenant)

- An app-owned operator capability (for example `operators` table or
  `users.is_operator`) is separate from tenant roles and is granted only by
  direct database operation by the service owner.
- `/admin` console (and `/v1/admin` API, operator-only, all actions written
  to a new `audit_events` table):
  - tenants: list, search, view plan/quota/usage and subscription status;
  - users: list, view memberships, deactivate/reactivate accounts;
  - plans and quotas: override a tenant's tier/limits with an audit reason;
  - feature flags;
  - audit log viewer;
  - break-glass: an explicit, time-limited and audited access grant to a
    specific workspace for support/abuse handling; note bodies and attachments
    are not otherwise visible to operators.
- Operators cannot use tenant RLS paths to silently read content; break-glass
  actions are logged with actor, tenant, reason and expiry.

## Plans, entitlements and billing (Stripe)

- Tiers: **Free** (small limits, local features only), **Pro** (individual),
  **Team** (shared workspaces, member management, larger limits). Monthly with
  optional yearly; **14-day Pro trial without a card**. Prices and numeric
  limits are held in a versioned config file, finalized before launch.
- `tenants` gain subscription fields (`subscription_tier`,
  `subscription_status`, `trial_ends_at`, `stripe_customer_id`,
  `stripe_subscription_id`); the entitlement service derives limits (storage
  and attachments, members per workspace, AI defaults/features) from the tier
  and operator overrides.
- Enforcement is server-side in the API and workers: over-quota writes,
  uploads, invites and optional AI calls are rejected with a clear message;
  existing data is never deleted on downgrade (ADR
  [0004](decisions/0004-unlimited-data-retention.md)).
- Stripe Billing: Checkout for upgrades, Customer Portal for plan/payment
  management (owner/admin only, via BFF), `POST /webhooks/stripe` with
  signature verification and idempotent handling of subscription lifecycle and
  invoice events, trial start/end, audit rows for every change. Stripe Tax (or
  configured equivalent) handles VAT; invoices and receipts are Stripe's.
- Secrets: `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`,
  `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY` (see [deployment.md](deployment.md)).

## Data model additions (planned)

- `tenants`: `subscription_tier`, `subscription_status`, `trial_ends_at`,
  `stripe_customer_id`, `stripe_subscription_id`, `feature_overrides jsonb`.
- `audit_events` (new, append-only): `id`, `actor_user_id`, `tenant_id`
  (nullable for operator actions), `action`, `target_type`, `target_id`,
  `metadata jsonb`, `ip_hash`, `created_at`; retained per policy.
- `operators` (or `users.is_operator`): operator flag, granted_by,
  created_at, revoked_at.
- `plan_catalog.json` (repo config): tier limits and Stripe price ids per
  environment.
- No new tenant-scoped tables with RLS impact beyond `audit_events`; existing
  RLS tests must still pass.

## Out of scope for the first step

- Self-hosted password auth, magic-link auth, usage-based metering of
  platform AI (AI keys remain BYO), tax filing, dunning customisation,
  multi-currency prices, enterprise invoicing.

## Testing requirements

- Clerk: JWT validation and webhook sync with generated keys; member
  management rules including last-owner protection and admin limits; password
  reset and invitation flows verified in the Clerk test instance.
- Operator: authorization denies non-operators, every operator action writes
  an audit row, break-glass expiry, no note content in operator read paths.
- Plans/billing: entitlement derivation, quota enforcement on documents,
  attachments, members and AI, downgrade without deletion, Stripe webhook
  signature and idempotency, trial start/end, operator override.
- UI: Members page and `/admin` console tests; i18n parity in English and
  Spanish; accessibility checks.

## Rollout checklist (before launch)

1. Owner provides Clerk production instance, keys, webhook endpoint and SMTP.
2. Implement member management, operator console and `audit_events`.
3. Implement plan catalog, entitlements, quota enforcement and Stripe
   test-mode flows; then live Stripe account, products/prices and webhooks.
4. Terms, privacy policy, subprocessor list (Clerk, Stripe, hosting) and
   support/break-glass procedure published.
5. Verify sign-up → workspace → invite → note → upgrade → downgrade →
   cancellation → deletion end to end, then sign off launch.
