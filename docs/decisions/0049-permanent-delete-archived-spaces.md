# 0049 — Permanent deletion of archived spaces

- Status: Accepted; implemented
- Date: 2026-12-22
- Deciders: repository owner (kerk1v)

## Context

Spaces could be archived and unarchived (ADR
[0048](0048-para-code-workflow.md)), and the older `DELETE /spaces/{id}` only
soft-deleted a space (`deleted_at`) while moving its notes to the Inbox. There
was no way for a user to permanently remove an archived space from the
workspace, and archived spaces were hidden by default with no way to open
their management actions.

## Decisions

- **Archived-only hard delete endpoint:** `DELETE /v1/workspaces/{tenant}/spaces/{space_id}/permanent`
  (members only, tenant-scoped). It requires the space to be archived
  (`archived_at` set); an active space returns `409 space-not-archived` with
  "Archive the space before permanently deleting it". Unknown or cross-tenant
  ids return `404 space-not-found`.
- **Notes are preserved:** documents filed in the space are moved to the
  Inbox (`space_id = null`, `inbox = true`); their own `archived_at` state is
  unchanged. The space row is then hard-deleted. This cannot be undone, unlike
  archive/unarchive and the existing soft delete.
- **UI:** the Spaces panel gains a **Show archived spaces / Hide archived
  spaces** toggle that requests `GET /spaces?include_archived=true` and lists
  archived spaces with their badge, **Unarchive** and **Delete permanently**
  actions. **Delete permanently** requires an inline confirmation stating that
  notes move to the Inbox and the action cannot be undone. Archived spaces are
  not offered in the space filter chips. Viewers see the list but no actions.
  All labels, confirmation and status strings are translated in the ten
  locales.
- **No migration:** existing columns (`spaces.archived_at`, `spaces.deleted_at`)
  already support this; the endpoint removes the row and moves notes in one
  transaction.

## Consequences

- Users can clean up archived PARA spaces for good without losing notes; the
  notes remain available in the Inbox (and stay archived if they were
  archived).
- Pressing **Add PARA spaces** after a permanent delete recreates a missing
  PARA starter space of that kind (the normal idempotent starter behaviour).
- The old soft `DELETE /spaces/{id}` remains for non-archived spaces in the
  Settings spaces panel; the new endpoint is the irreversible cleanup path for
  archived spaces.

## Verification

- Backend tests: permanent delete requires archive (409 for active), moves
  notes to Inbox with `space_id = null` and `inbox = true`, removes the space
  from `include_archived` lists, 404 on repeat/cross-tenant, 403 for viewer.
- Web tests: toggle shows archived spaces, confirmation is required before any
  request, DELETE `/spaces/{id}/permanent` is sent, and the archived space
  disappears after refresh; ten-locale key parity.
- Full API `ruff`/`pytest`, web `tsc`/`eslint`/`vitest`/`build`; deployed and
  verified live.
