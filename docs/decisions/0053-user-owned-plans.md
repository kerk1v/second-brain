# 0053 — Plans belong to users and apply to all workspaces they own

- Status: Accepted; implemented (migration `0018_user_plans`)
- Date: 2026-12-22
- Deciders: repository owner (kerk1v)

## Context

ADRs [0039](0039-account-layer-local-auth-implementation.md),
[0040](0040-operator-plan-catalog-pricing.md), [0041](0041-stripe-billing-integration.md)
and [0047](0047-admin-plans-and-socios-aspathi.md) stored the plan and
subscription state on each workspace (`tenants.settings` and billing columns
on `tenants`). A user can own several workspaces, so the same person could
hold different plans per workspace, get separate limits for each, and create
multiple workspaces to multiply quotas. The owner asked that a plan belong to
the user who owns one or more workspaces, that limits apply to the sum of all
workspaces they own, and that the admin workspace list show the owner's name
and email and be filterable by owner.

## Decision

- **User-owned billing record.** New table `user_billing` keyed by `user_id`
  (one row per user) holds `plan`, `subscription_status`, `plan_source`,
  `billing_interval`, `stripe_customer_id`, `stripe_subscription_id`,
  `current_period_end`, `trial_ends_at`, `trial_used` and
  `feature_overrides`. It is account-level data without tenant RLS; only the
  owning user's billing endpoints and the operator console read it.
- **Primary owner.** A workspace's plan owner is its primary owner: the
  earliest active `owner` membership (ties by user id) whose user is not
  deleted. This matches the owner shown in the admin console.
- **Plan scope.** A user's plan and entitlements apply to all non-deleted
  workspaces whose primary owner is that user. There is no per-workspace plan
  and no per-workspace override. Changing the plan from any owned workspace
  changes it for all of them.
- **Quota usage is summed across owned workspaces.** New SECURITY DEFINER SQL
  functions (`workspace_owner_id`, `user_owned_workspace_ids`,
  `user_owned_usage`) return the primary owner and aggregate counts across
  their workspaces: documents, distinct active members (a person belongs to
  the account once even when they are in several owned workspaces), distinct
  pending invitation emails and attachment storage. Document creation,
  invitation/member acceptance and attachment presign compare these totals
  against the owner's plan limits. Migration `0019_usage_distinct_members`
  switches the member/invitation aggregates to distinct counts so owning many
  workspaces alone never consumes member seats.
- **Billing endpoints operate on the owner.** The existing workspace-scoped
  routes (`GET /billing`, `POST /billing/checkout`,
  `POST /billing/activate`, `POST /billing/portal`) remain for UI context but
  resolve the workspace's primary owner and read/update that user's
  `user_billing` row. Only the primary owner can change the plan (checkout,
  activate, portal); other members, including workspace admins, get the plan
  read-only and `can_manage=false`. The response exposes the plan owner,
  number of owned workspaces and summed usage.
- **Stripe is user-scoped.** Checkout metadata and `client_reference_id` use
  the owner's user id; the Stripe customer and subscription ids live on
  `user_billing`. Webhooks resolve the user by metadata `user_id`, existing
  customer id, user-id `client_reference_id`, or (for older events) a
  `tenant_id` resolved to its primary owner. Plan/subscription events update
  the user's billing row and are audited as user-level events.
- **Operator console.** Admin users (`GET /v1/admin/users`) include each
  user's plan, plan source, subscription status, owned workspace count, summed
  owned usage and plan limits. `PATCH /v1/admin/users/{user_id}` accepts
  `plan`, `subscription_status`, `trial_ends_at`, `overrides` and `reason`
  for the plan itself (plan assignment is on the user, never on a workspace)
  and audits `operator.plan_assigned` against the user. Tenant summaries
  derive plan, status, trial and entitlements from the owner's billing row and
  include owner name and email. The plan usage counter counts workspaces via
  their owner's plan; plan deletion is blocked while any user billing row uses
  the plan.
- **Workspace list.** The `/admin` workspace list displays the owner's name
  and email beside the workspace slug, the owner's plan read-only, and
  per-workspace counts without plan limits; an owner selector filters the list
  to workspaces owned by one user. The plan selector lives in the users list,
  not in workspace rows.
- **Migration `0018_user_plans`.** Creates `user_billing` and the helper
  functions, migrates each existing owner to the highest-value plan among
  the workspaces they own (copying subscription/trial/override state),
  creates Free rows for users without one, strips billing keys from
  `tenants.settings` and drops the billing columns from `tenants`.
  New registrations/bootstrap/seed create a Free billing row.

## Consequences

- Limits (documents, members, storage) and prices follow the person, not the
  workspace: owning several workspaces no longer multiplies quota.
- Co-owners share the primary owner's plan; transferring or removing the
  primary owner changes which user's plan covers the workspace.
- Stripe customers and subscriptions belong to the user, so invoices and the
  Customer Portal follow the same account across owned workspaces.
- Revoking a grant or downgrading a plan never deletes data; over-limit
  writes are rejected with `plan-limit-reached` or `storage-quota-exceeded`.
- Workspace `settings` no longer contains billing state; older clients that
  read it must use the billing endpoints instead.

## Verification

- Backend: migration/schema guard assert revision `0018_user_plans`, the
  `user_billing` columns and that tenant billing columns are gone. New
  `tests/test_user_plan_scope.py` proves a plan assigned to one owned
  workspace applies to a second owned workspace, document/storage/member
  limits sum across both, and a non-owner workspace admin cannot manage the
  plan. Billing, Stripe, plan and account suites cover owner-scoped checkout,
  activation, webhook lifecycle and operator assignment.
- Web: admin-console tests cover owner name/email, owner selector filtering
  and both workspaces; billing-panel tests cover plan owner, workspace count,
  summed usage and the owner-only permission message; ten-locale parity.
- Full API `ruff`/`pytest`, web `tsc`/`eslint`/`vitest`/`build`; live
  verification on `secondbrain-test`.
