# 0032 — Wiki links as inline wikiLink nodes in the editor, synced to document_links and the graph

- Status: Accepted; implemented
- Date: 2026-12-20
- Deciders: repository owner (kerk1v)

## Context

Notes can link to each other by typing `[[Title]]`, which the backend extracts
from plaintext into `document_links` (link type `wiki`) and the graph API
renders as directed edges. After the TipTap editor replacement (ADR
[0031](0031-editor-tiptap-images-v2.md)) the repository owner asked to create
links between notes directly from the WYSIWYG editor so they appear in the
graph. A plain-text-only approach is fragile (titles can be ambiguous, links
are not represented in the document JSON) and has no picker.

## Options considered

1. Keep plain text `[[Title]]` only and add no editor UI.
2. Add an inline TipTap `wikiLink` node with attributes `documentId` and
   `title`, inserted from a workspace note picker in the toolbar and from a
   `[[Title]]` input rule; sync links from the document JSON with the
   existing plaintext fallback (selected).
3. Store links only in a separate graph API call from the editor (not
   document content).

## Decision

- **Inline `wikiLink` node** (atom, inline, selectable) with attrs
  `documentId` (string or null) and `title`. Resolved links render as an
  anchor to `/app/{workspace}/doc/{documentId}` (class `wiki-link`);
  unresolved links render as a non-navigable span with a dashed style
  (`wiki-link wiki-link--unresolved`). The node is part of the ProseMirror
  schema in both the web editor and the realtime server
  (`services/realtime/src/schema.ts`) so Yjs collaboration round-trips it.
- **Creating links in the editor:**
  - Toolbar button **Link to note** opens an accessible note picker
    (`NoteLinkPicker`, role dialog) that searches the workspace through
    `GET /v1/workspaces/{tenant}/documents?q=...&limit=20`, excludes the
    current note and inserts a `wikiLink` node with the selected document's
    id and title.
  - Typing `[[Title]]` is converted by an input rule into an unresolved
    `wikiLink` node (documentId null, title). On save the backend resolves it
    by exact title to a live document in the same tenant, or stores it as an
    unresolved link (ghost node in the local graph).
- **Backend link sync:** `extract_content_links` walks the v2 document for
  `wikiLink` nodes; `sync_wiki_links` deletes and re-inserts `wiki` rows in
  `document_links` from node links plus `[[Title]]` plaintext matches,
  deduplicated. A node's `documentId` is only honoured when it identifies a
  live (not soft-deleted) document in the same tenant; otherwise it falls back
  to title resolution or an unresolved link. This runs on document
  create/capture/update, version restore and realtime snapshots.
  `extract_plaintext` emits `[[Title]]` for `wikiLink` nodes so search,
  hashing and plaintext previews include the link title.
- **API list filter:** `GET /v1/workspaces/{tenant}/documents` accepts optional
  `q` (case-insensitive title filter, tenant-scoped) for the picker.
- **Graph and backlinks:** unchanged consumers of `document_links`; resolved
  links produce edges in local and workspace graph views, unresolved links
  produce ghost nodes in the local graph, and backlinks list source notes.

## Consequences

- Resolved note links are explicit in the document JSON (not only in
  plaintext), survive collaboration/offline merges through Yjs, and appear in
  the graph immediately after save/snapshot.
- Existing plaintext `[[Title]]` links remain supported and are backfilled on
  the next save of their note.
- Renaming a target note still updates `document_links.target_document_id` by
  title; the wikiLink node keeps its original display title until edited (the
  graph uses the live document title).
- The picker currently selects existing notes only; creating a new note from
  the picker is out of scope.

## Verification

- Backend tests: node links resolved by id and by title, unresolved/ghost
  links, deleted/cross-tenant ids not linked, plaintext fallback and dedupe,
  graph local/workspace edges, backlinks, document list `q` filter.
- Web tests: wikiLink render/parse (resolved anchor with workspace URL,
  unresolved span), picker search/exclude current/insert node in document,
  input rule conversion in extension config; full typecheck/lint/build.
- Realtime tests: ProseMirror/Yjs round-trip preserves `wikiLink` attrs.
- Live check on `secondbrain-test`: create links from API/editor flow and
  verify graph edge and backlinks.
