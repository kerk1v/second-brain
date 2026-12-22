# 0048 — PARA structure and CODE workflow support

- Status: Accepted; implemented
- Date: 2026-12-22
- Deciders: repository owner (kerk1v)

## Context

An assessment of the app against Building a Second Brain's CODE workflow
(Capture, Organize, Distill, Express) and PARA structure (Projects, Areas,
Resources, Archives) found: Capture was strong; Organize had generic Spaces,
Inbox, tags, links, graph and search but no PARA semantics or Archive state;
Distill lacked highlight/progressive summary storage; Express had workspace
export only. The owner asked to document and implement the recommended gaps.

## Decisions

### PARA structure in existing Spaces (no new folder system)

- `spaces` gain `kind` (`project`, `area`, `resource`, `archive`, default
  `resource`), `outcome` (project result, 500 chars), `status`
  (`active`, `paused`, `completed`), `due_date` (date) and `archived_at`.
  Constraints enforce the allowed kind/status values.
- Space API: create/update accept the new fields; `PATCH` accepts
  `archived: bool`; `GET /spaces` excludes archived spaces by default and
  supports `include_archived`, `kind` and `status` filters. Members may
  change space metadata; viewers read only.
- `POST /spaces/para?locale=<code>` creates the four starter spaces **Projects**,
  **Areas**, **Resources** and **Archive** idempotently (skips any active
  kind), using localized names for all ten supported locales (for example
  Projekte/Bereiche/Ressourcen/Archiv in German); the locale comes from the
  request or the user's saved preference, falling back to English. When a
  PARA kind exists only as an archived space, the endpoint restores that
  space (clearing `archived_at`) rather than creating a duplicate, so notes
  already filed there reappear; existing active spaces are never renamed. The
  Spaces panel shows a status message when PARA spaces were added/restored or
  already exist (all ten locales). Archived spaces can additionally be shown
  with a toggle and permanently deleted after confirmation (ADR
  [0049](0049-permanent-delete-archived-spaces.md)).
  The Spaces panel offers **Add PARA spaces** and shows kind/status badges,
  project outcome and due date, plus project fields when creating a space.
- Notes gain `archived_at` (non-destructive Archive). `PATCH /documents/{id}`
  accepts `archived: bool`; `GET /documents` excludes archived notes by
  default and supports `archived=include|only`, `has_summary`, `space_kind`
  and `space_status` filters. Archived notes remain readable, restorable and
  in Trash semantics unchanged; search and the workspace graph exclude them
  unless `include_archived=true` (search) and graph stays active-only.

### Distill

- New `highlight` mark (TipTap Highlight) in the editor toolbar, realtime
  schema and plaintext/Markdown handling. Existing notes are unaffected.
- Notes gain an explicit `summary` field ("Summary / key points", textarea in
  the editor, saved with normal document PATCH). `POST /documents/{id}/summary`
  sets/clears the summary without a version conflict, used by the AI assistant
  **Save as note summary** action on `summarize` messages for members; the
  assistant remains explicit, BYO and usage-metered. Notes with a summary are
  flagged "distilled" in lists and smart lists.
- Note summaries are included in Markdown export and in the shared-note view.

### Capture and Express

- Quick capture (dialog and panel) accepts an optional `source_url` (validated
  http/https) and, in the dialog, a target space; the offline queue stores
  both and replays them. Capture with only a source URL creates a note titled
  from the URL host; the URL is shown in the editor and shared view.
- Notes accept `source_url` in create/update; the editor shows a Source URL
  field.
- **Markdown export:** `GET /v1/workspaces/{tenant}/documents/{id}/export/markdown`
  returns a `.md` file with title, optional summary/source and ProseMirror
  content converted to Markdown (headings, marks including highlight, links,
  wiki links, images with captions, lists, tasks, quotes, code, dividers).
  The editor offers **Export Markdown**.
- **Read-only share links:** `document_share_links` table (forced RLS, token
  stored only as SHA-256 hash, optional expiry 1–365 days, revocable) with
  member endpoints `GET/POST/DELETE /v1/workspaces/{tenant}/documents/{id}/share-links`
  and public `GET /v1/share/{token}` backed by a `SECURITY DEFINER` lookup
  function that returns only the shared document's title, content, plaintext,
  summary, source URL and update time (never other workspace data). The
  editor's **Share link** panel creates/copies/revokes links; the public web
  page `/share/[token]` renders the snapshot read-only with localized
  unavailable state.
- **Smart lists:** `GET /v1/workspaces/{tenant}/smart-lists` returns counts
  for Inbox, active Projects, Areas, Resources, Distilled notes and Archive;
  the Notes view shows smart-list filter buttons (Active, Projects, Areas,
  Resources, Distilled notes, Archive) driving the document list filters.

### Data model and compatibility

- Migration `0015_para_code`: spaces columns/constraints, documents
  `archived_at`, `summary`, `source_url`, `document_share_links` table with
  forced RLS/app grants, and `fetch_shared_document(text)` function.
- Existing spaces default to `kind = 'resource'`, `status = 'active'`; existing
  documents keep `archived_at = NULL`, `summary = NULL`, `source_url = NULL`.
  No backfill is needed.
- All new UI strings and help texts are translated in the ten locale
  catalogues.

## Consequences

- PARA is expressed through existing Spaces and note metadata rather than a
  new hierarchy; users can adopt it incrementally with **Add PARA spaces**.
- Completed projects and inactive material can move to Archive without
  deletion and without cluttering lists, search or the graph.
- Distillation becomes a persistent note artifact (highlight + summary) that
  survives editing, export and sharing; AI summaries remain opt-in per note.
- Share links bypass sign-in only for the specific snapshot while active;
  revocation and expiry take effect immediately, and document changes after
  link creation are reflected because the link resolves the live document.
- No external AI calls, credentials or costs are added by this work.

## Verification

- Backend: `tests/test_para_code.py` covers space kind/status/outcome/due/
  archive filters, idempotent PARA starter spaces, note archive/summary/
  source URL/capture options, smart-list counts, Markdown export, share link
  create/list/public/revoke/cross-tenant denial and archived search default;
  schema guard updated. Full API suite and `ruff` pass.
- Web: editor extension highlight tests, document editor save of summary/
  source/archive, quick capture source URL, SpacesPanel PARA create/archive/
  PARA starter, ShareLinksPanel create/revoke, SharedNoteView render and
  unavailable state; full typecheck, lint, tests and build pass.
- Realtime: highlight schema mirror retained in Yjs round-trip tests.
- Deployed to `secondbrain-test` with migration `0015_para_code` and verified
  live (spaces, archived notes, summary, Markdown export, public share page).
