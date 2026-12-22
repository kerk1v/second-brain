# 0047 — Admin-assigned non-paid plans and restricted plan access ("Socios ASPATHI")

- Status: Accepted; implemented (migration `0017_plan_access`); plan ownership later moved to users by [ADR 0053](0053-user-owned-plans.md)
- Date: 2026-12-22
- Deciders: repository owner (kerk1v)

## Context

The owner wants two changes to the operator-managed plan catalog (ADR
[0040](0040-operator-plan-catalog-pricing.md)):

1. Non-paid plans for potential signups that **only an admin can assign** —
   users cannot self-select or self-subscribe to them.
2. A plan named **"Socios ASPATHI"** that only **users designated by an
   admin** can subscribe to.

Today `plan_catalog` has limits, prices, trial days, `is_active` and
`position`; every active plan is listed by `GET /v1/billing/plans` and any
workspace owner/admin can start a Stripe Checkout for any active paid plan
or be assigned a plan by an operator via `PATCH /v1/admin/tenants/{id}`.
There is no notion of who may choose or receive a plan.

## Decisions

### Plan access policy

- Add an `access_policy` column to `plan_catalog`
  (`text not null default 'public'`, check in `public`, `admin_only`,
  `granted`), managed in the `/admin` plan editor with a localized selector
  and shown as a badge in the admin plan list.
- **`public`** (default; existing Free, Pro, Team): listed in
  `GET /v1/billing/plans` and selectable/subscribable by workspace
  owners/admins as today.
- **`admin_only`**: non-paid plans intended for potential signups that an
  operator hands out manually. They are never listed in the public plan list,
  never accepted by the Checkout or activation endpoints by workspace users,
  and can only be assigned from the operator console. Assignment applies
  immediately without Stripe (plan prices are expected to be 0; a paid
  `admin_only` plan is still operator-assigned only and never self-purchased).
  Operator assignment is audited (`operator.plan_assigned`, with reason
  optional metadata) and records `plan_source = "operator"` in the tenant
  settings so it can be distinguished from a Stripe subscription.
- **`granted`**: plans that require an active per-user designation (below).
  The public plan list includes them only for callers with an active grant;
  Checkout/activation rejects callers without one with
  `403 plan-grant-required`; the UI hides the plan otherwise. If both prices
  are 0, an eligible user activates it with
  `POST /v1/workspaces/{tenant}/billing/activate` (owner/admin, grant checked,
  immediate plan switch, audited `billing.plan_activated`); if priced, the
  standard Stripe Checkout is used after the same grant check.
- The Free fallback plan must remain `public`: the API rejects changing the
  fallback plan to `admin_only` or `granted`, and rejects deactivating or
  deleting it (existing guards). Operators create additional non-paid
  `admin_only` plans (for example "Starter promo", "Partner") instead of
  hiding the default signup plan.

### Admin designations for granted plans

- New table `plan_grants` (migration `0017_plan_access`):
  `id`, `plan_id` (FK `plan_catalog.id`, cascade), `user_id` (FK `users.id`,
  cascade), `granted_by` (operator user id), `reason text not null`,
  `created_at`, `revoked_at nullable`, `expires_at nullable`. A partial unique
  index enforces at most one active grant per `(plan_id, user_id)` where
  `revoked_at is null`. Grants are global operator data (not tenant-owned) and
  are visible only through operator endpoints/console; the granted user sees
  only their own eligibility in billing.
- Operator-only endpoints: `GET /v1/admin/plans/{plan_id}/grants`,
  `POST /v1/admin/plans/{plan_id}/grants` (designate an existing user by user
  id or e-mail, reason required), `DELETE /v1/admin/plans/{plan_id}/grants/{grant_id}`
  (revoke). Every create/revoke writes `audit_events`
  (`operator.plan_grant_created`, `operator.plan_grant_revoked`).
- Designation applies per **user**, not per workspace. A workspace is eligible
  for a granted plan when the owner/admin initiating the subscription holds
  an active grant (not revoked, not expired) for that plan; this lets a
  designated member activate it on their personal workspace or on a team
  workspace they administer. Grants are checked server-side on every
  list/checkout/activate call.
- Revoking a grant stops new subscriptions and activations and hides the plan
  for that user; workspaces already on the plan are not silently downgraded
  by the revocation — an operator assigns a different plan or the paid
  subscription ends normally. Expired grants behave like revoked grants.

### "Socios ASPATHI" plan

- Seeded plan id `socios-aspathi`, label `Socios ASPATHI`, `access_policy =
  granted`, `is_active = true`. Limits, description, trial days and prices are
  operator-configurable in the plan catalog like any other plan; this ADR does
  not fix their numeric values. A zero-price configuration is activated
  without Stripe; a priced configuration uses Stripe Checkout for granted
  users.
- Only users designated by an operator through `plan_grants` for
  `socios-aspathi` see it in Settings → Plan and billing and can subscribe or
  activate it. Non-designated users get the same not-found/hidden behaviour as
  any other unavailable plan; direct API calls are rejected with
  `plan-grant-required`.
- The admin plan editor exposes the Socios ASPATHI plan's grant list with
  designate/revoke controls and the grant reason; the operator can also still
  assign it directly to a workspace from the tenant plan selector.

### Visibility, UI and audit summary

- `GET /v1/billing/plans` accepts the authenticated user; returns active
  `public` plans plus active `granted` plans for which that user has an active
  grant. `admin_only` plans are never returned to non-operators.
- `BillingStatusOut` (or the public plan item) exposes `access_policy` and
  whether the plan is currently eligible for the caller, so the billing panel
  can show "Socios ASPATHI" to eligible users and hide other restricted plans.
- `/admin` tenant plan assignment continues to list all plans (operators may
  assign `admin_only` and `granted` plans to any workspace); a plan selector
  label/badge marks non-public policies.
- Audit events: `operator.plan_created/updated/deleted` gain the policy value;
  new `operator.plan_grant_created/revoked`, `operator.plan_assigned`, and
  `billing.plan_activated`.
- All new UI strings (access-policy selector, badges, grant management, empty
  states, error messages) are added to all ten locale catalogues.

## Consequences

- Operators can hand out non-paid plans to selected signups without exposing
  them to self-service checkout; the default Free plan and the public catalog
  stay unchanged for ordinary users.
- "Socios ASPATHI" is a granted plan: it exists in the catalog, is invisible
  and unusable without a designation, and is managed through the same operator
  plan editor with a grant list.
- The billing UI and API must check eligibility server-side; hiding plans in
  the UI is not the security boundary.
- Existing plan catalog rows migrate with `access_policy = 'public'`, so
  behaviour for Free/Pro/Team does not change until an operator sets a policy
  or seeds the Socios ASPATHI plan.
- Grants are user-level, so subscription eligibility depends on the
  owner/admin who initiates the change; revoking a grant does not forcibly
  downgrade existing workspaces (explicit operator action remains available).

## Implementation notes

- Migration `0017_plan_access` adds `plan_catalog.access_policy` with its
  check constraint, creates `plan_grants` with the partial unique active-grant
  index and grants runtime access, and seeds `socios-aspathi` as a granted
  zero-price plan.
- API: `GET /v1/billing/plans` filters to public plans plus granted plans with
  an active (unrevoked, unexpired) grant for the caller; `POST
  /v1/workspaces/{tenant}/billing/checkout` and `POST
  /v1/workspaces/{tenant}/billing/activate` enforce `plan-admin-only` and
  `plan-grant-required`; activation switches to a zero-price plan immediately
  and writes `billing.plan_activated`; operator assignment records
  `plan_source = "operator"` and `operator.plan_assigned`; grant endpoints
  write `operator.plan_grant_created` / `operator.plan_grant_revoked`.
- Web: the `/admin` plan editor has an access-policy selector and badge, and
  granted plans show the designation list with email/reason/expiry form and
  revoke action; the tenant plan selector marks non-public plans. The billing
  panel lists paid plans plus eligible granted plans, shows an "Invitation
  only" badge, and activates zero-price granted plans without Stripe. New
  strings exist in all ten locales.

## Verification

- Backend: `services/api/tests/test_phase6_plan_access.py` covers policy
  validation, Free-fallback guard, public grant list visibility, checkout and
  activate denials, granted activation, priced granted checkout denial of
  activation, expired/revoked grants, grant CRUD and audit rows, and operator
  assignment without Stripe; schema guard asserts revision `0017_plan_access`.
- Web: admin-console tests cover the policy selector/badge and grant
  designate/revoke flow; billing-panel tests cover eligible granted plan
  visibility, badge, zero-price activation, hiding ineligible/admin-only plans
  and current-plan badge; i18n parity holds across ten locales.
- Full API `ruff`/`pytest`, web `tsc`/`eslint`/`vitest`/`build` pass; live
  verification on `secondbrain-test` is done when the deployment is updated.
