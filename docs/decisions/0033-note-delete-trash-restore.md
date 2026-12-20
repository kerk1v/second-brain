# 0033 — Deleting notes: soft delete, visible Trash with restore, and permanent delete

- Status: Accepted; implemented
- Date: 2026-12-20
- Deciders: repository owner (kerk1v)

## Context

The API already supported soft-deleting a note (`DELETE /v1/workspaces/{tenant}/documents/{id}`
set `deleted_at`), but the only control was a button at the very bottom of the
editor page. Lists (Notes, Inbox, search, Now), note links and the graph had no
delete action, and there was no way to see deleted notes or restore one. The
owner reported "there is no option to delete notes". The ADHD-friendly design
requires a visible Trash with restore and undo for destructive actions
([adhd-friendly.md](../adhd-friendly.md)).

## Options considered

1. Hard-delete immediately (rejected: no undo, loss of history and audit trail,
   and existing retention rules require soft delete with a grace window).
2. Make the editor-only delete button more visible (rejected as the only
   change: lists still have no delete and deleted notes are unreachable).
3. Soft delete from lists and the editor, visible Trash list with restore,
   Undo banner after list deletion, and permanent delete from Trash (selected).

## Decision

- **Soft delete** (`DELETE /v1/workspaces/{tenant}/documents/{id}`, member or
  higher) sets `deleted_at`, bumps `version`, bumps `updated_at`, removes the
  user's pin and queues a `document.deleted` outbox event so the worker removes
  derived data (chunks/embeddings, Meilisearch projection). The note disappears
  from notes/Inbox lists, search, Now, graph edges, backlinks, wiki-link
  resolution and exports; direct reads return 404. Version history, tags,
  attachments and body remain stored for restore.
- **Delete controls:**
  - Notes/Inbox list (`DocumentsPanel`): each row has a **Delete note** button
    (owner/admin/member only, hidden for viewers). Clicking reveals an inline
    confirmation ("Delete this note?", **Delete** / **Cancel**) on that row —
    no modal dialog.
  - Editor (`DocumentEditor`): **Delete note** sits in the top action row next
    to Pin/Save with the same inline confirmation. The old bottom-of-page
    delete block is removed. On success the browser goes to Trash so the note
    is visibly recoverable.
- **Undo after list deletion:** after confirming from the list, a polite
  status banner shows "“Title” moved to Trash." with **Undo** (calls restore)
  and **Dismiss**. No artificial timeout hides the banner.
- **Trash API (member or higher; viewers get 403 and the nav link is hidden):**
  - `GET /v1/workspaces/{tenant}/trash?limit=` lists soft-deleted notes newest
    deletion first with `deleted_at` (summary fields only, no content).
  - `POST /v1/workspaces/{tenant}/documents/{id}/restore` clears `deleted_at`,
    updates `updated_at`/`updated_by`, queues `document.changed` so embeddings
    and search projection rebuild, and returns the document detail. Restoring a
    live note is an idempotent no-op; unknown or cross-tenant ids return 404
    (no enumeration).
  - `DELETE /v1/workspaces/{tenant}/trash/{id}` permanently deletes a note that
    is already trashed: removes reminder notifications and reminders for the
    note, attachment rows and their S3 objects, then the document row (cascade
    removes versions, tags, chunks, realtime snapshots/states, search sync
    state, pins and outgoing links). Links in other notes pointing at the
    deleted note are kept as unresolved links (`target_document_id` set to
    null) so the text remains. A `document.deleted` event finalises search
    projection cleanup. Live notes and unknown/cross-tenant ids return 404.
- **Trash page:** `/app/{workspace}/trash` (nav item **Trash**, hidden for
  viewers) lists deleted notes with title and deletion time, **Restore**, and
  **Delete forever** behind an inline confirmation that warns it cannot be
  undone.
- **Retention:** soft-deleted notes remain in Trash until restored or
  permanently deleted, or until the workspace is purged. ADR 0004 allows an
  automatic grace-window purge; no automatic purge job is implemented yet —
  permanent deletion is explicit in Trash.

## Consequences

- Deleting a note is discoverable in lists and at the top of the editor, is
  recoverable (Undo or Trash > Restore), and viewers/other tenants cannot
  delete, list Trash, restore or purge.
- Soft delete and restore re-use the existing outbox/worker cleanup and
  re-indexing; agents later see restored notes in search/graph again after the
  worker processes `document.changed`.
- Permanent delete removes attachment objects from Silo; storage failures on
  that cleanup are not retried automatically (follow-up).
- Existing soft-deleted notes in a workspace become visible in Trash without
  data migration.

## Verification

- Backend tests: soft delete hides note from list/search/Now/direct read and
  appears in Trash; restore returns the detail, clears `deleted_at` and emits
  `document.changed`; idempotent restore; permanent delete is refused for live
  notes, removes document/versions/attachments/S3 objects, clears link targets
  and queues cleanup; viewer and cross-tenant permissions (403/404).
- Web tests: list delete with inline confirmation and Undo; viewer has no
  delete; editor delete goes to Trash; Trash restore, delete-forever
  confirmation/cancel and viewer message; English/Spanish catalogue parity.
- Live check on `secondbrain-test`: delete from API, see it in Trash, restore,
  delete again and purge; notes list/graph exclude trashed notes.
