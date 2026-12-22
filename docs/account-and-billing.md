# Accounts, workspaces, operators and billing

**Status:** Account layer implemented in ADR
[0039](decisions/0039-account-layer-local-auth-implementation.md) (2026-12-21):
built-in email/password registration, login, e-mail verification and password
recovery with SMTP e-mail; workspace member management and invitations; a
global operator console with audit log; and a Free/Pro/Team plan and quota
engine; Stripe Checkout / Customer Portal / webhooks (ADR 0041, active in
Stripe test mode); legal pages; and audited break-glass content access (ADR
0042). The test deployment runs `AUTH_MODE=local`. **Still pending:** optional
Clerk production setup and Stripe live-mode keys/webhook. This page keeps the
full design; implemented parts are marked below.

## Why it is missing

- Registration, login and password recovery were delegated to Clerk from the
  start; no real Clerk instance exists here, so only a dev sign-in is wired.
- Workspace creation, invitations and role changes were assumed to be done in
  Clerk Organizations; the app only exposes `/v1/me`.
- A global operator/admin was never part of Phases 1–5; the design has only
  tenant roles (`owner`, `admin`, `member`, `viewer`) and tenant-scoped RLS.
- Billing was deferred by ADR [0003](decisions/0003-saas-subscription-tiers.md)
  to "before public launch" and placed in Phase 6.

## Identity and registration

**Implemented (local accounts, ADR 0039):** `AUTH_MODE=local` uses app-owned
email + password accounts (scrypt hashes, min 10 characters, lockout after 5
failed attempts for 15 minutes), e-mail verification tokens (24 h), password
reset tokens (1 h), and verification/reset e-mails sent through SMTP
(`mail.spainip.es`, mailbox `secondbrain@conxtor.com`, sealed in
`secondbrain-accounts`). Web pages: `/sign-up`, `/sign-in`,
`/forgot-password`, `/reset-password`, `/verify-email`; BFF route
`/api/auth/local/[action]`. Dev auth (`AUTH_MODE=dev`) stays test-only.

**Clerk remains an optional alternative backend** (mode `clerk`):

- **Sign-up / sign-in / password recovery / verification / MFA / OAuth:**
  Clerk. The web app uses Clerk's components or hosted pages when
  `AUTH_MODE=clerk`.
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

## Workspaces and members

**Implemented (ADR 0039):** `/v1/workspaces/{tenant}/members` and
`/invitations`, public `/v1/invitations/{token}` and `/accept`, and a
**Members** panel in Settings. Invitations are e-mailed (7-day token) and must
be accepted by a signed-in user with the invited address. Owner/admin rules
apply (admins cannot change/remove owners; last owner protected; no
self-removal); changes are audited; invites are checked against the plan
member limit.

**Clerk Organizations variant (not configured):**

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

**Implemented (ADR 0039):** `users.is_operator`; `/v1/admin/tenants`,
`/v1/admin/users`, `/v1/admin/audit`; `/admin` console (tenants with plan,
status, entitlements and usage; plan/status/trial/override updates; users
with disable/enable and operator toggles; audit log). Operators cannot disable
or demote themselves; operator transactions use a transaction-local
`app.operator` flag; the console shows metadata only. The operator account in
the test deployment is `volker@kerkhoff.es`, bootstrapped from the sealed
`secondbrain-accounts` secret; its credentials are kept only in the owner's
gitignored `.local/admin-credentials.txt`.

**Design:** an app-owned operator capability (for example `operators` table or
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

**Implemented (ADR 0039 and ADR
[0040](decisions/0040-operator-plan-catalog-pricing.md)):** plans live in the
`plan_catalog` table (migration `0010_plan_catalog`) and are managed by
operators from the `/admin` console or `GET/POST/PATCH/DELETE /v1/admin/plans`.
Each plan has `max_members`, `max_documents`, `storage_bytes`,
`monthly_price_usd`, `yearly_price_usd`, `trial_days`, `is_active` and
`position`; the console shows assigned workspaces and the yearly savings
percentage. Seeded plans: Free (1 / 500 / 100 MB, $0/$0), Pro (1 / 10,000 /
5 GB, $8/month or $80/year, 14-day trial), Team (25 / 50,000 / 50 GB,
$20/month or $200/year, 14-day trial). Plan changes apply immediately to
workspaces on that plan; quota enforcement covers documents, attachments and
members; the Free fallback plan cannot be deactivated or deleted and plans in
use cannot be deleted. Tenant `plan`, `subscription_status`, `trial_ends_at`
and `feature_overrides` live in `tenants.settings`; operator changes are
audited. Stripe Checkout, Customer Portal, `/webhooks/stripe` and trial
automation are implemented (ADR 0041); prices are sent as inline `price_data`
from the plan catalog rather than Stripe price ids.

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
- **Stripe Billing (implemented, ADR
  [0041](decisions/0041-stripe-billing-integration.md)):** Checkout Sessions
  with inline `price_data` from the plan catalog monthly/yearly prices (no
  Stripe products/prices needed), trial days for first subscriptions, Customer
  Portal for plan/payment management, and `POST /v1/webhooks/stripe`
  (public, signature-verified, idempotent via `stripe_events`) handling
  checkout completion, subscription created/updated/deleted and
  invoice.paid/payment_failed. Plan, status, interval, trial/period dates and
  Stripe ids are stored on the workspace; cancellation downgrades to Free and
  keeps the customer id; every change is audited. Settings → Plan and billing
  shows the current plan, purchasable plans with Monthly/Yearly buttons and
  year savings, and Manage subscription. Stripe Tax, invoices and receipts
  come from the Stripe account.
- Secrets: `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` (API only; the web
  hook BFF forwards raw payloads and signatures). In `secondbrain-test` they
  live in the sealed `secondbrain-stripe` Secret (restricted test key +
  webhook signing secret); the webhook endpoint URL is
  `https://sb-test.kerkhoff.es/api/webhooks/stripe` with events
  `checkout.session.completed`, `customer.subscription.*`, `invoice.paid`,
  `invoice.payment_failed`. **Active in Stripe test mode** on
  `secondbrain-test`; live mode needs the owner's live key and live webhook
  endpoint.

### Plan access policies (planned, ADR [0047](decisions/0047-admin-plans-and-socios-aspathi.md))

- `plan_catalog` gains an `access_policy` column: **`public`** (visible and
  self-selectable — existing Free/Pro/Team), **`admin_only`** (non-paid plans
  for potential signups that only an operator can assign; never listed or
  purchasable by users) and **`granted`** (visible/usable only for users
  designated by an operator). The Free fallback plan must stay `public`;
  operators create separate admin-only plans instead of hiding Free.
- Operator-only assignments of `admin_only` plans apply without Stripe and are
  audited; plan assignment from `/admin` can use any policy.
- Per-user designations live in `plan_grants` (`plan_id`, `user_id`,
  `granted_by`, `reason`, `created_at`, `revoked_at`, `expires_at`) with
  operator-only `GET/POST/DELETE /v1/admin/plans/{plan_id}/grants` endpoints
  and audit events. A workspace is eligible for a granted plan when the
  owner/admin initiating the change holds an active grant.
- **"Socios ASPATHI"** is seeded as plan id `socios-aspathi`, label
  `Socios ASPATHI`, `access_policy = granted`; limits and prices are
  operator-configurable (0-price granted plans activate without Stripe via
  `POST /v1/workspaces/{tenant}/billing/activate`; priced ones use Checkout
  after the grant check). Non-designated users do not see it and direct API
  calls fail with `plan-grant-required`.
- Public plan list and billing status expose policy/eligibility for the caller
  (public plans plus granted plans the user has an active grant for; never
  `admin_only`). Revoking a grant blocks new activations/checkouts and hides
  the plan; existing workspaces on the plan are not silently downgraded.
- Test case for implementation: migration `0015_plan_access`, updated Free
  fallback guard, filtered public plans, checkout/activate denials, grant
  CRUD and audit rows, admin policy selector and grant list UI, localized
  strings.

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
- `plan_catalog.access_policy` (`public`/`admin_only`/`granted`) and
  `plan_grants` (`id`, `plan_id`, `user_id`, `granted_by`, `reason`,
  `created_at`, `revoked_at`, `expires_at`; partial unique active grant per
  plan+user) — ADR 0047. `plan_grants` is global operator data, not
  tenant-owned; no tenant RLS change.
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
