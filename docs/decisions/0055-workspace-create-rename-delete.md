# 0055 — Users can create, rename and delete workspaces

- Status: Accepted; implemented
- Date: 2026-12-23
- Deciders: repository owner (kerk1v)

## Context

Users previously had no way to create or delete a workspace. Only the
registration flow created a personal workspace; the rest required another
account or an invitation. The workspace switcher only switched between
existing memberships, and the design table listed "Delete workspace" as an
owner capability that was never implemented. Workspaces are user-owned for
plans (ADR [0053](0053-user-owned-plans.md)); users need to be able to manage
the set of workspaces they own.

## Decision

- **Create:** `POST /v1/workspaces` (any authenticated user) with `name`
  (1–80 characters, whitespace trimmed). Creates a new tenant with a unique
  slug derived from the name and the creator as `owner`. The workspace is
  immediately usable; the creator can switch to it and start writing. Audited
  as `workspace.created`. No per-plan workspace-count limit is added; plan
  limits (documents, members, storage) continue to apply to the sum of all
  workspaces owned by the user.
- **Rename:** `PATCH /v1/workspaces/{id}` with `name`. Only the primary
  workspace owner may rename (same rule as plan management); other members
  and non-members get `403 workspace-owner-required`. Audited as
  `workspace.renamed`.
- **Delete:** `DELETE /v1/workspaces/{id}`. Primary owner only
  (`403 workspace-owner-required` for others; `404` for unknown workspaces).
  Rejected with `409 last-workspace` if it is the owner's only active
  workspace. Deletes the workspace's tenant-owned rows in dependency order
  (documents, links, versions, chunks, tags, spaces, attachments metadata,
  reminders, notifications, realtime/snapshot state, outbox rows, AI data,
  support data, invitations, memberships, preferences) and the tenant row;
  attachment objects in S3 are deleted best-effort after the database commit.
  The deletion is audited as `workspace.deleted` with the workspace name and
  slug (the audit event itself is kept with `tenant_id = null`). Deleted
  workspaces disappear from `/v1/me` and from every member's switcher;
  references to them return `403`/`404`.
- **UI:** the workspace switcher is always a menu (also when the user has one
  workspace), scrolls when there are many workspaces, shows each workspace's
  name and unique slug (so same-named workspaces such as "Personal" can be
  told apart) and offers **New workspace** with a small accessible dialog
  (name field, Create/Cancel). Owned workspaces in the menu have a delete
  control (hidden when it is the only workspace) that opens a confirmation
  dialog with the name and slug; after deletion the switcher refreshes and
  navigates to another workspace when the current one was removed. Settings
  also has a **Workspace settings** card for the owner with a rename form and
  the same confirmed delete (the last-workspace error is shown inline). All
  strings translated in the ten locales.

## Consequences

- Users can organise work into separate workspaces without creating extra
  accounts, and can remove workspaces they no longer need.
- Deletion is immediate and irreversible (no grace-period purge job); the
  confirmation dialog states this. A future soft-delete/grace window can be
  added on top of the same endpoint.
- Deleting a workspace removes other members' access and their notes in that
  workspace; memberships and invitations for that workspace are removed.
- The primary owner is the only user who can rename or delete a workspace;
  workspace admins cannot.
- S3 object deletion is best-effort: a storage failure leaves orphaned
  objects (logged by the storage layer) but never blocks the database
  deletion.

## Verification

- Backend `tests/test_workspace_management.py`: create (trimmed name, unique
  slug, usable immediately, auth/validation), rename, audit rows, primary
  owner-only rename/delete (admin member and stranger denied), deletion
  removes tenant, membership and document rows and keeps the audit event,
  repeat delete returns 404, last workspace returns 409.
- Web `tests/workspace-switcher.test.tsx` (create dialog posts the name and
  navigates to the new workspace; menu shows slugs; delete control on owned
  workspaces with confirmation; navigating away when the current workspace is
  deleted; inline last-workspace error), `tests/settings-view.test.tsx`
  (rename PATCH, confirmed DELETE, last-workspace error inline, no request
  before confirmation), ten-locale parity.
- Full API `ruff`/`pytest`, web `tsc`/`eslint`/`vitest`/`build`; live
  verification on `secondbrain-test`.
