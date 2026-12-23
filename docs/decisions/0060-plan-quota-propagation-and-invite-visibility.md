# 0060 — Plan quota edits propagate to all users and invite UI follows the plan limit

- Status: Accepted; implemented
- Date: 2026-12-23
- Deciders: repository owner (kerk1v)

## Context

Plans are stored in the global `plan_catalog` table and assigned to a user on
the `user_billing` row (ADR [0053](0053-user-owned-plans.md)). Entitlements
must be read from the catalog on every check so that changing a plan's
`max_members`, `max_documents` or `storage_bytes` applies to every user on the
plan immediately, without reassigning the plan or touching each user row.
The Attachments/Members settings panel previously showed the invite form to
every workspace owner/admin even when the plan's member limit was already
reached; the API rejected the invitation only after submission.

## Decision

- **Live plan catalog lookup:** every entitlement calculation
  (`tenant_entitlements`, billing status, admin user/tenant lists, document,
  attachment and invitation enforcement) loads `plan_catalog` at request time.
  A plan quota edit therefore changes the effective limits of all users on
  that plan immediately. Explicit per-user `feature_overrides` remain an
  operator exception layered on top of the plan and are not cleared by a plan
  edit.
- **Billing status exposes invite allowance:** `GET /v1/workspaces/{tenant}/billing`
  now includes `usage.pending_invitations` and `can_add_members`, computed as
  `usage.members + usage.pending_invitations < plan.max_members`. The same
  formula is used by the invitation endpoint (`ensure_can_add_member`), so the
  UI and API agree.
- **Invite form only when the plan allows it:** the Members panel fetches the
  billing status, shows the invite form only for an owner/admin when
  `can_add_members` is true, and otherwise shows a translated plan-limit note.
  Pending invitations stay visible so they can still be revoked. Inviting
  invalidates the billing status so seat usage updates immediately.
- **Admin refresh:** saving a plan in the admin console invalidates the admin
  users, admin tenants, billing status and public plan queries in addition to
  the plan list, so quotas shown in the console refresh at once.

## Consequences

- Operators can raise or lower a plan quota in one place and every user on
  the plan gets the new limits on their next request; no per-user migration
  or reassignment is needed.
- Owners/admins stop seeing an invite form that cannot succeed; the plan
  limit message explains why. The API still enforces the limit as the source
  of truth.
- `BillingUsageOut` gains a `pending_invitations` field; existing clients
  that ignore it are unaffected.

## Verification

- Backend tests: two users on a custom plan both receive updated
  `max_members`, `max_documents` and `storage_bytes` in billing status and
  the admin users list after a plan PATCH; lowered limits block new
  invitations, documents and uploads immediately; `can_add_members` is false
  on Free (owner fills the single seat), becomes true on Team and accounts for
  pending invitations.
- Web tests: the Members panel hides the invite form and shows the plan-limit
  note when `can_add_members` is false, still lists pending invitations, and
  shows the form when the plan allows it; i18n key parity covers all ten
  languages.
- Full API `ruff`/`pytest`, web `tsc`/`eslint`/`vitest`/`build`; live check on
  `secondbrain-test`.
