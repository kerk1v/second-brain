# 0040 — Operator-managed plan catalog with limits and monthly/yearly pricing

- Status: Accepted; implemented
- Date: 2026-12-21
- Deciders: repository owner (kerk1v)

## Context

ADR [0039](0039-account-layer-local-auth-implementation.md) introduced the
Free/Pro/Team plan engine with limits hard-coded in `app/billing/plans.py`.
The owner asked to let operators set up plan limits and pricing, create new
plans, and set special prices for yearly versus monthly subscriptions from the
admin pages.

## Decision

- **Database plan catalog.** A global `plan_catalog` table (migration
  `0010_plan_catalog`, not tenant-scoped) holds each plan: `id` (lowercase
  slug), `label`, `description`, `max_members`, `max_documents`,
  `storage_bytes`, `monthly_price_usd`, `yearly_price_usd`, `trial_days`,
  `is_active` and `position`. It is seeded with Free (0/0), Pro ($8/80,
  14-day trial) and Team ($20/200, 14-day trial). Prices are USD per month or
  per year; a yearly price lower than 12× monthly is shown as a savings
  percentage.
- **Plan resolution from the catalog.** `resolve_plan`/`entitlements_for` read
  the catalog (with the built-in defaults as a fallback when the table is
  empty), so changes to a plan's limits or prices apply immediately to
  workspaces on that plan; quota enforcement for documents, attachments and
  members uses the catalog. A tenant whose stored plan id no longer exists
  falls back to the Free plan. Per-tenant `feature_overrides` still take
  precedence over plan limits.
- **Operator API (`/v1/admin/plans`, operator-only, audited):**
  - `GET /v1/admin/plans` lists plans ordered by position with
    `assigned_tenants` and `yearly_savings_percent`.
  - `POST /v1/admin/plans` creates a plan (`id` 2–40 lowercase letters, digits
    or hyphens; duplicate ids return 409 `plan-exists`).
  - `PATCH /v1/admin/plans/{id}` partially updates label, description, limits,
    monthly/yearly prices, trial days, active flag and position.
  - `DELETE /v1/admin/plans/{id}` deletes a plan only when no workspace is
    assigned to it (`409 plan-in-use` otherwise).
  - The Free fallback plan must stay active and cannot be deleted
    (`409 default-plan-locked`). All changes write audit events
    (`operator.plan_created`, `operator.plan_updated`,
    `operator.plan_deleted`).
- **Admin UI.** The operator console (`/admin`) gains a **Plans, limits and
  pricing** card: each plan shows assigned workspaces, active state and yearly
  savings, and has an inline editor for name, description, max members, max
  notes, storage (MB, stored as bytes), monthly price, yearly price, trial
  days and active flag plus Save/Delete; a **New plan** form creates plans.
  The workspace plan selector now uses the catalog (active plans plus the
  workspace's current plan).

## Consequences

- Operators can tune limits and prices and add plans without a deploy; the
  Stripe integration (not yet implemented) will map checkout prices to these
  plan ids/prices.
- Price changes are not versioned historically; the catalog stores only the
  current price. Invoices/receipts will come from Stripe once billing is
  wired.
- Price is not enforced at the API level because no payment provider is
  connected yet; quotas are enforced, and plan assignment/limits are visible
  to operators.
- The catalog has no RLS (it is global configuration); only the operator API
  and internal plan-resolution reads touch it.

## Verification

- Backend: `ruff check` clean; full pytest 139 passed including
  `tests/test_phase6_plans.py` (default catalog and pricing, savings
  percentage, create/validate/duplicate, partial updates, fallback-plan
  protection, assignment with entitlements and immediate quota enforcement,
  delete in-use/unused plans, deactivation, audit entries, stale plan
  fallback).
- Web: `tsc`, `eslint` clean; vitest 29 files / 135 tests including admin
  console tests for plan listing, editing prices/limits, creating and deleting
  plans and the catalog-driven workspace plan selector; production build
  succeeds.
- Live: operator console `/admin` shows the plan catalog; creating a
  temporary plan, editing its prices/limits, assigning a workspace to it
  (entitlements reflected the edited values), delete refused while in use and
  allowed after moving the workspace back, editing and restoring Pro's
  monthly/yearly prices were all verified against `secondbrain-test`.
