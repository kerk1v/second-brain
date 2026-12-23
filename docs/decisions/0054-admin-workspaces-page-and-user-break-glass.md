# 0054 — Separate admin workspaces page and user-targeted break-glass access

- Status: Accepted; implemented (migration `0020_break_glass_user_target`)
- Date: 2026-12-23
- Deciders: repository owner (kerk1v)

## Context

The operator console `/admin` had grown to contain plan management, the
workspace list, the users list, break-glass grants and the audit log on one
long page. Break-glass grants targeted a workspace (`tenant_id`), even though
plans and ownership are now user-scoped (ADR [0053](0053-user-owned-plans.md)).
The owner asked to move workspaces to a dedicated page under `/admin` and to
move break-glass from workspaces to users.

## Decision

- **Workspaces page.** The workspace list lives on `/admin/workspaces`
  (operator-only, `AdminWorkspacesView`): owners filter, owner name and email
  per workspace, the owner's plan read-only, subscription status and
  per-workspace counts. `/admin` keeps users, plan catalog and links to
  Workspaces, Audit log and Support. No plan selector or break-glass action is
  shown on workspace rows.
- **User-targeted break-glass.** `break_glass_grants` now points at `user_id`
  instead of `tenant_id` (migration `0020_break_glass_user_target`, backfilled
  from each workspace's primary owner). The operator console offers the
  break-glass button on user rows; `POST /v1/admin/break-glass` accepts
  `user_id`, reason (≥ 10 characters) and minutes (5–240). Grants expose the
  target user's name and email, and RLS on the table is operator-only.
- **Scope of a grant.** While active (not expired, not revoked, owned by the
  requesting operator), a grant can list and read documents that are in the
  target user's workspaces: documents authored by the user or documents in
  workspaces where the user has an active owner membership. Other users'
  documents are never reachable through the grant (404). Reads remain
  read-only, update `last_used_at` and are audited as
  `operator.break_glass_read`; grant and revoke write
  `operator.break_glass_granted` / `operator.break_glass_revoked`.
- **Admin viewer.** `/admin/break-glass/{grant_id}` shows the target user's
  name and email and lists the accessible notes with their workspace name.
- **Copy and docs.** Break-glass texts in all ten locales now refer to a
  user's notes across their workspaces; the admin workspaces page has a
  localized subtitle.

## Consequences

- Break-glass is aligned with the user-owned plan model: one grant covers all
  of a user's notes across their workspaces, rather than one grant per
  workspace.
- `break_glass_grants` no longer carries `tenant_id` or tenant RLS; it is
  global operator data protected by the `app.operator` transaction flag.
- Existing active grants are migrated to the primary owner of their former
  workspace; expired/revoked grants are preserved with the same target.
- The operator console is shorter; workspace administration has its own
  route and navigation link.

## Verification

- Backend: `tests/test_phase6_launch.py` covers user-targeted grant creation
  (user id validation, reason/minutes validation), listing/reading only the
  user's documents, refusal of another user's document, revoke/expiry (410),
  and audit rows; schema guard expects revision `0020_break_glass_user_target`
  and no longer lists `break_glass_grants` among tenant tables.
- Web: new `tests/admin-workspaces-view.test.tsx` covers workspace owner
  filtering and the separate page; `admin-console.test.tsx` covers Workspaces
  link, absence of the workspace list on `/admin`, and break-glass button on a
  user row posting `user_id`; `break-glass.test.tsx` covers the user-targeted
  form, grants list and viewer; ten-locale parity.
- Full API `ruff`/`pytest`, web `tsc`/`eslint`/`vitest`/`build`; live
  verification on `secondbrain-test`.
