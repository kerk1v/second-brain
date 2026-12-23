# Accounts, workspaces, operators and billing

**Status:** the account layer is implemented in ADR
[0039](decisions/0039-account-layer-local-auth-implementation.md) (2026-12-21)
and uses built-in local accounts only (ADR
[0051](decisions/0051-local-accounts-only.md)): email/password registration,
login, e-mail verification and password recovery with SMTP e-mail; workspace
member management and invitations; a global operator console with audit log;
and a Free/Pro/Team plan and quota engine. Stripe Checkout / Customer Portal /
webhooks are implemented (ADR 0041, active in Stripe test mode). Legal pages
and audited break-glass content access are implemented (ADR 0042). The test
deployment runs `AUTH_MODE=local`. **Still pending:** Stripe live-mode
keys/webhook.

## Identity and registration

**Implemented (local accounts, ADR 0039):** `AUTH_MODE=local` uses app-owned
email + password accounts (scrypt hashes, 10-character minimum, lockout after
5 failed attempts for 15 minutes), e-mail verification tokens (24 h),
password reset tokens (1 h), and verification/reset e-mails sent through SMTP
(`mail.spainip.es`, mailbox `secondbrain@conxtor.com`, sealed in
`secondbrain-accounts`). Sessions are API-issued, audience-scoped JWTs held
in an httpOnly cookie (`sb_session`) and forwarded by the Next.js BFF as a
bearer token. Web pages: `/sign-up`, `/sign-in`, `/forgot-password`,
`/reset-password`, `/verify-email`; BFF route `/api/auth/local/[action]`.
Signed-in users can change their password in Settings → Password: the
Password panel calls `POST /v1/auth/change-password` through the BFF action
`/api/auth/local/change-password` (current password + new password + confirm),
which updates the hash, clears lockouts, invalidates unused reset tokens and
records `user.password_changed`. Changing or email-resetting a password
invalidates earlier sessions: `users.password_changed_at` (migration
`0022_user_password_changed`) works together with a password-version claim in
each session token, and the response/BFF replaces the user's own cookie with
a fresh session token (ADR
[0061](decisions/0061-user-password-change.md)).
`AUTH_MODE=dev` remains test-only and is rejected in production. Email
addresses are unique per account (case-insensitive unique index on
`lower(email)`); registering an address that already has an account,
including a disabled one, returns `409 email-in-use` (ADR
[0056](decisions/0056-unique-email-accounts.md)). There is no external
identity provider; users, workspaces, memberships and invitations are owned
by the API and Postgres. **Post-MVP (not implemented):** Google and
Apple sign-in as additional OIDC methods for local accounts is designed in
[post-launch-improvements.md](post-launch-improvements.md#2-google-and-apple-sign-in-for-local-accounts)
and recorded in ADR [0052](decisions/0052-google-apple-sign-in.md).

## Workspaces and members

**Implemented (ADR 0039):** `/v1/workspaces/{tenant}/members` and
`/invitations`, public `/v1/invitations/{token}` and `/accept`, and a
**Members** panel in Settings. Invitations are e-mailed (7-day token) and must
be accepted by a signed-in user with the invited address. Owner/admin rules
apply (admins cannot change/remove owners; last owner protected; no
self-removal); changes are audited; invites are checked against the plan
member limit. Registration creates a personal workspace with the new user as
owner.

## Global operator (cross-tenant)

**Implemented (ADR 0039):** `users.is_operator`; `/v1/admin/tenants`,
`/v1/admin/users`, `/v1/admin/audit`; `/admin` console (the scrollable,
searchable users list showing each user's plan, owned workspaces and summed
usage vs plan limits, with plan assignment, disable/enable, operator toggles
and break-glass; plan catalog; links to `/admin/workspaces`, `/admin/audit`
and `/admin/support`). The `/admin/workspaces` page lists workspaces with the
owner's name/email, owner plan and per-workspace counts and filters by owner;
the `/admin/audit` page shows the audit log (ADR
[0054](decisions/0054-admin-workspaces-page-and-user-break-glass.md)). Operators cannot disable
or demote themselves; operator transactions use a transaction-local
`app.operator` flag; the console shows metadata only. The operator account in
the test deployment is `volker@kerkhoff.es`, bootstrapped from the sealed
`secondbrain-accounts` secret; its credentials are kept only in the owner's
gitignored `.local/admin-credentials.txt`. Break-glass content access is
user-targeted: an audited, reason-bound, time-limited grant from a user row
lets the operator read that user's notes (documents authored by them or in
workspaces they own) at `/admin/break-glass/{id}` (ADRs 0042, 0054).

## Workspace management

Any signed-in user can create a workspace from the workspace switcher
(`POST /v1/workspaces`); the creator becomes its owner. The switcher shows
workspace names with their unique slugs and offers a delete control for owned
workspaces (with confirmation). The primary owner can also rename or delete a
workspace from Settings → Workspace settings (`PATCH`/`DELETE
/v1/workspaces/{id}`); deletion is permanent and refused for the owner's only
workspace (ADR [0055](decisions/0055-workspace-create-rename-delete.md)). Plan limits apply
to the sum of all workspaces owned by the user (ADR
[0053](decisions/0053-user-owned-plans.md)).

## Data export and import

**Implemented (ADR [0062](decisions/0062-export-import-zip.md)):** Settings
has an **Export and import** panel. `GET /v1/me/export.zip` downloads all of
the user's exportable workspaces as one ZIP; `GET
/v1/workspaces/{tenant}/export.zip` downloads the current workspace. Each
workspace folder contains `manifest.json`, `Notes/` (one JSON note file with
normalized ProseMirror content and metadata) and `Attachments/` (original
bytes with the original filenames). Owners/admins export the whole workspace;
members export only their own notes/attachments; viewers cannot export
(ADR 0018). `POST /v1/import/zip` imports an export ZIP into an existing
workspace (`?workspace_id=`) or creates a new workspace (`?name=`)
including spaces, tags, links, summaries and attachments with rewritten ids;
the import enforces plan document/storage limits and rejects invalid or
unsafe archives. Export and import actions are audited.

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
$20/month or $200/year, 14-day trial). The cost model behind those paid-plan
prices (Hetzner Object Storage + a €20/month server, 50 users at month 3 and
100 at month 6, 50% gross-margin target) is documented in
[docs/pricing-cost-model.md](pricing-cost-model.md); it records the analysis
only and does not change the catalog. **Since ADR
[0053](decisions/0053-user-owned-plans.md) a plan belongs to the user (the
workspace's primary owner), not to an individual workspace**, and applies to
the sum of all workspaces whose primary owner is that user. Plan changes
(including editing a plan's `max_members`, `max_documents` or `storage_bytes`
in the admin catalog) apply immediately to every user on that plan and every
workspace they own — entitlements are resolved from `plan_catalog` on each
request, not copied onto user or workspace rows (explicit per-user
`feature_overrides` are the only exception and remain layered over the plan).
Quota enforcement sums documents and attachments and counts distinct members
and pending invitation emails across those workspaces (owning many
workspaces alone never consumes member seats);
the Free fallback plan cannot be deactivated or deleted and plans in use
cannot be deleted. Plan, subscription, trial and override state live on the
user's `user_billing` row; operator changes are audited. Stripe Checkout, Customer
Portal, `/webhooks/stripe` and trial automation are implemented (ADR 0041);
prices are sent as inline `price_data` from the plan catalog rather than
Stripe price ids.

- Tiers: **Free** (small limits, local features only), **Pro** (individual),
  **Team** (shared workspaces, member management, larger limits). Monthly with
  optional yearly; **14-day Pro trial without a card**. Prices and numeric
  limits are held in the plan catalog, finalized before launch.
- `user_billing` (keyed by `user_id`) holds `plan`, `subscription_status`,
  `plan_source`, `billing_interval`, `stripe_customer_id`,
  `stripe_subscription_id`, `current_period_end`, `trial_ends_at`,
  `trial_used` and `feature_overrides`; the entitlement service derives
  limits (storage and attachments, members, documents, AI defaults/features)
  from the owner's plan and operator overrides. The **primary owner** is the
  earliest active owner membership (ties by user id) of the workspace.
- Enforcement is server-side and summed across all workspaces owned by that
  user (SQL functions `workspace_owner_id`, `user_owned_workspace_ids`,
  `user_owned_usage`): document creation, invitation/member acceptance and
  attachment presign compare aggregate usage with the plan limits.
  Over-quota writes, uploads and invites are rejected with a clear message;
  existing data is never deleted on downgrade (ADR
  [0004](decisions/0004-unlimited-data-retention.md)).
- Billing routes stay workspace-scoped for UI context but operate on the
  owner's `user_billing` row: `GET /v1/workspaces/{tenant}/billing` returns
  the plan owner, number of owned workspaces and summed usage (including
  `pending_invitations`) with `can_manage` true only for that owner and
  `can_add_members` true while `members + pending_invitations < max_members`;
  checkout, activate and portal require the primary owner
  (`workspace-owner-required` otherwise). Stripe metadata and
  `client_reference_id` carry the user id. The Members panel only shows the
  invite form when `can_add_members` is true and otherwise explains the plan
  limit (ADR [0060](decisions/0060-plan-quota-propagation-and-invite-visibility.md)).
- **Stripe Billing (implemented, ADR
  [0041](decisions/0041-stripe-billing-integration.md)):** Checkout Sessions
  with inline `price_data` from the plan catalog monthly/yearly prices (no
  Stripe products/prices needed), trial days for first subscriptions, Customer
  Portal for plan/payment management, and `POST /v1/webhooks/stripe`
  (public, signature-verified, idempotent via `stripe_events`) handling
  checkout completion, subscription created/updated/deleted and
  invoice.paid/payment_failed. Plan, status, interval, trial/period dates and
  Stripe ids are stored on the user's billing row; cancellation downgrades to
  Free and keeps the customer id; every change is audited. Settings → Plan
  and billing shows the current plan, its owner, the number of owned
  workspaces, summed usage, purchasable plans with Monthly/Yearly buttons and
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

### Plan access policies (implemented, ADR [0047](decisions/0047-admin-plans-and-socios-aspathi.md))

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
  and audit events. A workspace is eligible for a granted plan when its
  primary owner holds an active grant (ADR [0053](decisions/0053-user-owned-plans.md)).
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
- Implemented in migration `0017_plan_access`: the `/admin` plan editor sets
  `access_policy`, protects the Free fallback, and lists/designates/revokes
  grants for granted plans; the admin users list assigns plans to users (not
  workspaces); the billing panel shows the account plan, its owner, owned
  workspace count and summed usage/limits, eligible invitation-only plans with
  a badge, and activates zero-price granted plans without Stripe.

## Data model additions

- `user_billing`: `user_id` PK (FK `users`), `plan`, `subscription_status`,
  `plan_source`, `billing_interval`, `stripe_customer_id`,
  `stripe_subscription_id`, `current_period_end`, `trial_ends_at`,
  `trial_used`, `feature_overrides jsonb`, timestamps (ADR 0053).
- `audit_events`: append-only, `id`, `actor_user_id`, `tenant_id` (nullable
  for operator actions), `action`, `target_type`, `target_id`,
  `metadata jsonb`, `ip_hash`, `created_at`; retained per policy.
- `users.is_operator`, `plan_catalog`, `plan_grants` and
  `plan_catalog.access_policy` (ADR 0047) as listed above.
- `plan_catalog.access_policy` (`public`/`admin_only`/`granted`),
  `plan_grants` and `user_billing` are global account/operator data; no
  tenant RLS change. Workspace `settings` no longer holds billing state and
  `tenants` no longer has billing columns.

## Out of scope for the first step

- Usage-based metering of platform AI (AI keys remain BYO), tax filing, dunning
  customisation, multi-currency prices, enterprise invoicing.

## Testing requirements

- Member management rules including last-owner protection and admin limits;
  password registration, verification, login, reset and invitation flows
  against the local API and SMTP sender.
- Operator: authorization denies non-operators, every operator action writes
  an audit row, break-glass expiry, no note content in operator read paths.
- Plans/billing: entitlement derivation, quota enforcement on documents,
  attachments, members and AI, downgrade without deletion, Stripe webhook
  signature and idempotency, trial start/end, operator override, plan access
  policies and grants.
- UI: Members page and `/admin` console tests; i18n parity across all
  supported locales; accessibility checks.

## Rollout checklist (before launch)

1. Confirm the SMTP mailbox, operator bootstrap credentials and Stripe
   test-mode secret are present in the deployment namespace.
2. Verify plan catalog, quota enforcement and Stripe test-mode flows; then
   live Stripe account, products/prices (catalog) and webhooks.
3. Terms, privacy policy, subprocessor list (hosting, mail, Stripe,
   user-chosen AI providers) and support/break-glass procedure published.
4. Verify sign-up → workspace → invite → note → upgrade → downgrade →
   cancellation → deletion end to end, then sign off launch.
