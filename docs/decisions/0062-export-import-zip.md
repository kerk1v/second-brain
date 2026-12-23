# 0062 — User data export and import as a workspace-structured ZIP

- Status: Accepted; implemented
- Date: 2026-12-23
- Deciders: repository owner (kerk1v)

## Context

The workspace JSON export returned metadata, note content and AI history, but
there was no UI to download it and it did not include the attachment bytes.
The owner asked for an option to export all of a user's data as a `.zip`
containing, per workspace, the notes and an attachment directory, and for that
same `.zip` to be importable into an existing or a new workspace.

## Decision

- **Archive layout.** The ZIP has a root `manifest.json` listing workspaces
  and one folder per workspace named from the workspace name (made unique if
  two workspaces share a name):
  - `manifest.json` — format/version, spaces, note index and attachment index
    (old ids, filenames, content types, original document ids);
  - `Notes/<note title>.json` — normalized ProseMirror content plus title,
    space id, tags, summary, source URL, archive flag and timestamps;
  - `Attachments/<original filename>` — the original attachment bytes.
- **Export endpoints.**
  - `GET /v1/workspaces/{tenant}/export.zip` exports one workspace.
  - `GET /v1/me/export.zip` exports every exportable workspace the signed-in
    user belongs to. Owners/admins export the whole workspace; members export
    only documents and attachments they created; viewer workspaces are
    skipped (ADR 0018). Export requests are audited (`workspace.exported`).
  - Export streams the ZIP from the API (no object-storage URL or presigned
    link); attachment bytes are read server-side with the storage client.
- **Import endpoint.** `POST /v1/import/zip` accepts a raw `application/zip`
  body with optional `?workspace_id={existing workspace}` or `?name={new
  workspace name}`. Without `workspace_id` a new workspace owned by the caller
  is created (named from `name`, the archive, or "Imported workspace").
  Importing into an existing workspace requires the `member` role; viewers
  are rejected. Multiple workspace folders in one archive merge into the
  target workspace. The import is audited (`workspace.imported`) and returns
  `{workspace_id, workspace_name, created_workspace, notes_imported,
  attachments_imported, spaces_created}`.
- **Round-trip fidelity.** Import creates missing spaces (matched by name,
  reusing existing spaces), tags (preserving colors), notes with versions and
  tags, and attachments with the original bytes, filenames and content types.
  Inline attachment ids in image/fileAttachment nodes and wiki-link document
  ids are rewritten to the new ids; note links are resynced after all notes
  exist. Image thumbnails are generated for imported images. Imported notes
  enqueue the normal `document.changed` outbox event for indexing.
- **Quotas and safety.** Import enforces the owner's plan document and storage
  limits (all-or-nothing transaction; partial objects are deleted on failure),
  validates attachment types and per-file size through the existing allowlist
  and 100 MB limit, rejects path traversal/duplicate entries/invalid JSON,
  caps archive request size and uncompressed size, and cleans up stored
  objects if the database transaction fails.
- **Settings UI.** Settings has an Export and import panel with:
  - "Export all my data" (user ZIP) and "Export this workspace" links (the
    latter hidden for viewers);
  - an import form choosing an existing writable workspace (or "New
    workspace" with a name field), selecting an export `.zip`, and showing the
    imported note/attachment counts or the API problem detail. All text is
    translated into the ten UI languages.

## Consequences

- Users can download one ZIP containing every workspace's notes and
  attachments and restore it into the same or a different workspace without
  losing note formatting, spaces, tags, summaries, links or attachment
  relationships.
- The export is synchronous in the API request; very large workspaces make a
  large response and hold the request for the duration. A background export
  job (Temporal) remains a possible future optimisation, but does not change
  the archive format.
- The existing JSON export (`GET /v1/workspaces/{tenant}/export`) remains for
  AI thread/usage metadata; the ZIP is the user-facing backup/restore format.

## Verification

- Backend tests: export ZIP contains root manifest, `Personal/manifest.json`,
  `Personal/Notes/*.json`, `Personal/Attachments/*`, note metadata and
  attachment bytes; import into a new workspace creates spaces, notes, tags,
  rewritten attachment and wiki-link references, previews and downloadable
  bytes; import into an existing workspace adds the notes; user export covers
  all accessible workspaces with member own-scope filtering; permissions
  (401/403 viewer/owner), invalid ZIP and traversal rejection; full API
  `ruff`/`pytest`.
- Web tests: Export and import panel links, new/existing workspace import
  request shape and responses, failure detail, hidden workspace export for
  viewers; i18n key parity covers all ten languages; web
  `tsc`/`eslint`/`vitest`/`build`.
