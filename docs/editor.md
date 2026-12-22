# Editor (TipTap / ProseMirror)

**Status:** implemented. The editor is **TipTap 3 (ProseMirror)** in
`apps/web`, replacing the Phase 2–4 BlockNote editor (ADR
[0031](decisions/0031-editor-tiptap-images-v2.md)). Live collaboration uses
Yjs via TipTap Collaboration + CollaborationCaret over the self-hosted
Hocuspocus server ([realtime.md](realtime.md)).

## Document model

- A document is a ProseMirror JSON document (`{ "type": "doc", "content": [...] }`)
  with standard nodes: paragraph, heading (levels 1–4), bullet/ordered/task
  lists, blockquote, code block, horizontal rule, hard break, and an inline
  **image** node.
- Stored wrapper in `documents.content` (**schema v2**):

```json
{
  "schema_version": 2,
  "doc": { "type": "doc", "content": [ ... ProseMirror nodes ... ] }
}
```

- Inline text marks: bold, italic, underline, strike, inline code and link
  (`mark` type `link` with `href`, `target`, `rel`).
- Block alignment: paragraph, heading and blockquote nodes carry an optional
  `textAlign` attribute (`left`, `center` or `right`; default left/null) via
  `@tiptap/extension-text-align` (ADR
  [0045](decisions/0045-text-alignment.md)), rendered as an inline
  `text-align` style and preserved by Yjs collaboration. Existing notes
  without the attribute render unchanged.
- **Images are inline nodes backed by attachments.** Node attrs:
  `attachmentId`, `src` (null for new images), `alt`, `title`, `widthPercent`
  (10–100 or null for natural size) and `caption` (ADR
  [0044](decisions/0044-resizable-images-captions-document-summaries.md)).
  The rendered `src` is derived at display time from
  `GET /v1/workspaces/{tenant}/attachments/{id}/content` (authenticated proxy
  through the Next.js BFF). Presigned URLs are never stored in content.
- Legacy BlockNote `schema_version: 1` blocks are converted to v2
  (`app/documents/legacy_blocks.py`, migration
  `0007_phase4_editor_v2`); the API still accepts v1 payloads on write and
  normalises them, and all reads return v2.
- `plaintext`, outgoing `document_links` and the content hash are derived
  from the v2 document on save.

## Supported node types

| Node | Purpose |
| --- | --- |
| Paragraph, heading (1–4) | Structured text; optional `textAlign` (left/center/right). |
| Bullet list, ordered list, task list | Lists and checklists (task items carry `checked`). |
| Blockquote, code block, horizontal rule | Quotes (blockquote supports `textAlign`), code, dividers. |
| Link, bold, italic, underline, strike, code | Inline marks. |
| Image (inline) | Attachment-backed image inserted at the cursor; rendered from the attachment content proxy, resizable (Small/Medium/Large/Original and drag) with an optional Confluence-style caption below. |
| wikiLink (inline) | Link to another note (`documentId`, `title`), inserted from the note picker or `[[Title]]` input rule; stored in `document_links` and shown in the graph. |
| fileAttachment (inline) | Non-image attachment card (`attachmentId`, `filename`, `contentType`, `sizeBytes`); rendered as a file-type icon with the filename below and an authenticated download link (ADR [0050](decisions/0050-drag-drop-attachments-file-cards.md)). |

Future custom nodes (callouts, AI suggestions) are additive and must degrade
to readable text for older clients.

## Editing experience

- WYSIWYG toolbar with marks, headings, lists, quote, code block, divider,
  link, insert image, text alignment (left/center/right icon buttons with
  `aria-pressed` and localized labels; `Mod-Shift-L/E/R` shortcuts),
  undo/redo; aria-pressed state reflects the selection.
- Images can be inserted at the cursor, pasted from the clipboard or dropped
  onto the editor. Each image uploads through the existing attachment
  presign → PUT → confirm flow linked to the current document and is inserted
  as an inline node with the returned `attachmentId`.
- **Resizing and captions (ADR 0044):** selecting an image shows a drag handle
  at the bottom-right and accessible presets **Small (25%)**, **Medium (50%)**,
  **Large (75%)** and **Original (100%)**; width is stored as `widthPercent`
  and cannot exceed the editor column. A caption input appears directly below
  the selected image ("Add a caption"); captions are stored in the node's
  `caption` attr, shown centered and muted, included in plaintext/search, and
  preserved by Yjs collaboration. Read-only users see the image and caption
  without editing controls.
- Markdown-style input shortcuts come from TipTap StarterKit (headings, lists,
  blockquote, code block); task lists from `@tiptap/extension-list`.
- Note links: the toolbar **Link to note** button opens a searchable picker of
  workspace notes (`GET /v1/workspaces/{tenant}/documents?q=...`) and inserts
  an inline `wikiLink` node with `documentId` and `title`. Typing `[[Title]]`
  is converted by an input rule into an unresolved `wikiLink` node that the
  backend resolves by exact title on save. Resolved links render as anchors
  to `/app/{workspace}/doc/{id}`; unresolved links render as dashed,
  non-navigable spans. See [Links and backlinks](#links-and-backlinks).
- Undo/redo is local for single-user editing; in collaborative mode the Yjs
  undo manager (`Collaboration` extension) replaces StarterKit history and
  does not revert other users' edits.

## Saving and persistence

There are two write paths; both end in Postgres.

1. **Single-user / no live session:** debounced save (proposed 800 ms after
   the last change, plus flush on blur, route change and `pagehide`) sends the
   document JSON with the expected `version`. Conflicts return `409` with the
   current server version; the UI offers reload/merge by showing the newer
   version rather than overwriting silently.
2. **Live collaboration:** edits flow through Yjs to the realtime provider.
   A debounced snapshot (for example every few seconds after activity and on
   session end) is written to Postgres as a new version. Snapshot writes are
   idempotent and authenticated, carrying tenant, document and version.

Save indicator states are explicit: `editing`, `saving`, `saved`, `offline —
queued`, `failed — retry`. Status is announced politely to screen readers and
never shown as a blocking modal.

### Versions

- Each persisted snapshot creates a `document_versions` row when the
  canonical title/content hash differs from the latest stored version.
- **Granularity (ADR
  [0014](decisions/0014-version-granularity.md)):** debounced save (800 ms
  after the last change, flushed on blur, route change and `pagehide`) and
  session end; explicit manual saves also snapshot. Unchanged saves do not
  create rows or increment `version`. Periodic time-based snapshots are not
  used.
- Version history lists time, author and source (`autosave`, `manual`,
  `restore`, `import`) in a compact, height-capped scrollable list (fixed
  maximum height with its own scrollbar and keyboard-focusable region) so the
  panel stays short regardless of how many versions exist. Each row shows the
  version, truncated title, time and source with a small Restore action (hidden
  for viewers and the current version).
- Restoring an old version creates a **new** version with the old content;
  history is never rewritten.
- Retention: retained indefinitely while the workspace exists; no automatic
  count/age pruning (ADR [0004](decisions/0004-unlimited-data-retention.md)).
  Subscription tier storage limits apply (ADR
  [0003](decisions/0003-saas-subscription-tiers.md)).

## Offline behavior

- **Phase 2 scope (ADR
  [0013](decisions/0013-phase2-scope-mobile-languages.md)):** offline support
  covers quick capture only (queued visibly). Opening or editing existing
  notes offline is not part of Phase 2.
- In Phase 3, with Yjs, the editor will initialize from cached content,
  queue changes locally (IndexedDB) and merge on reconnect using CRDT
  semantics; the snapshot then persists the merged document.
- Offline state is always visible; nothing claims `saved` until the server
  confirms. `queued offline` is distinct from `saved`.

## Collaboration

- Live rooms are per document and tenant-scoped (see
  [realtime.md](realtime.md)).
- Presence shows collaborator names and cursors; it can be hidden in Focus
  Mode to reduce distraction. Presence never reveals content outside the
  open room.
- Viewers receive read-only tokens and the API rejects writes; the editor is
  set read-only in the UI as well.
- Comment threads and suggestions are out of scope for the first release.

## Links and backlinks

- **Creating links:** select **Link to note** in the toolbar, search the
  workspace notes (title filter, tenant-scoped) and choose a target. An inline
  `wikiLink` node is inserted at the cursor with the target's `documentId` and
  title. Typing `[[Title]]` converts to an unresolved `wikiLink` node; on save
  the backend resolves it by exact title to a live document in the same
  tenant. The picker excludes the current note.
- **Cross-space links (ADR [0043](decisions/0043-cross-space-links.md)):**
  links are workspace-scoped, so a note in one space can link to a note in
  another space or in the Inbox. The picker lists notes from all spaces by
  default, labels each result with its space name (or Inbox) and offers a
  **Filter by space** select starting at **All spaces**. When a link without a
  usable id matches duplicate titles, resolution prefers the source note's own
  space (Inbox counts as a space), then the most recently updated note, then
  the highest id. Renaming a note does not retarget links already resolved to
  another note with the same title, and moving notes or deleting a space keeps
  links intact. Cross-tenant links remain forbidden.
- **Rendering:** resolved links are anchors to
  `/app/{workspace}/doc/{documentId}` (clicking in read-only mode navigates;
  in editing mode the node is selectable); unresolved links are dashed spans.
- **Sync:** on create, capture, update, version restore and realtime snapshots,
  the API extracts `wikiLink` nodes plus `[[Title]]` plaintext matches into
  `document_links` (link type `wiki`), resolving by live tenant document id
  first and exact title second; unresolved links keep a null target. Deleted
  or cross-tenant document ids never resolve. Duplicate titles/ids are
  deduplicated. `plaintext` contains `[[Title]]` for wikiLink nodes.
- **Graph and backlinks:** resolved links appear as edges in the local and
  workspace graph views and as backlinks on the target note; unresolved links
  appear as ghost nodes in the local graph. Cross-space links appear in both
  graph scopes, and the backlinks panel labels each source note with its space
  name (or Inbox). There is no create-new-note action in the picker yet.
- Link extraction ignores code blocks and plain URLs unless explicitly tagged.

## Deleting notes and Trash

- **Delete note** is in the editor top action row (next to Pin/Save) for
  owner/admin/member roles; it asks for confirmation inline and then opens
  Trash. The Notes and Inbox lists also have a per-row **Delete note** button
  with inline confirmation, followed by a status banner offering **Undo**.
- Deletion is a soft delete (`deleted_at`): the note disappears from lists,
  search, Now, graph and backlinks, while versions, tags, attachments and body
  are kept so it can be restored. Derived data cleanup runs through the
  outbox/worker.
- **Trash** (`/app/{workspace}/trash`, nav item hidden for viewers) lists
  deleted notes with deletion time, **Restore** and **Delete forever**
  (inline confirmation; cannot be undone). Restoring re-queues the note for
  search/embedding updates; permanent deletion removes the note's data and
  stored attachments and leaves links to it as unresolved ghosts.
- Viewers cannot delete, list Trash, restore or purge. See ADR
  [0033](decisions/0033-note-delete-trash-restore.md).

## Attachments in the editor

- Images render inline (`alt`/`title` from the filename or caption) through
  the authenticated content proxy; the attachment is linked to the document.
- Allowed inline image types are PNG, JPEG, GIF, WebP, AVIF and BMP; files
  over the attachment limit fail with a visible error. Pasted/dropped files
  are uploaded as attachments, never stored as base64 in JSONB.
- **Drag-and-drop and paste accept every allowed attachment type** (ADR
  [0050](decisions/0050-drag-drop-attachments-file-cards.md)). Inline images
  become `image` nodes. Other allowed files — HEIC/TIFF images, SVG/HTML
  (downloadable only), documents, audio, video and source code — become a
  `fileAttachment` card showing a file-type icon and the filename below;
  clicking the filename downloads the file through the authenticated
  `/attachments/{id}/download` proxy. The toolbar picker accepts the same
  set. The Attachments panel also accepts drag-and-drop with a highlighted
  drop zone. Unsupported files are rejected before upload with a visible
  message.
- Other files (PDF, Office, text) can also be added from the Attachments
  panel. Document
  attachments (PDF, text, Markdown, DOCX, PPTX, ODT) have a **Summarize
  document** action in that panel; the summary is generated on explicit
  request through the workspace's BYO AI provider (usage recorded as
  `attachment_summary`), stored on the attachment and shown in the panel with
  a **Regenerate summary** action for members. The **Help** icon beside the
  action explains that AI must be configured and that usage is counted.
- **Reuse existing attachments:** the editor toolbar has **Insert from this
  note**, which opens a picker listing ready attachments already uploaded to
  the current note (filename, size, thumbnail or file-type icon; pending and
  failed uploads are excluded). Choosing one inserts it at the cursor without
  uploading again: inline-renderable images become `image` nodes and other
  files become `fileAttachment` cards using the same node rules as drag-and-drop
  (ADR [0050](decisions/0050-drag-drop-attachments-file-cards.md)). Escape or
  the Close button dismisses the picker. It is available in both the
  single-user and collaborative editors.
- Failed image uploads show an inline error; the document is unchanged.

## Tag suggestions

- The note editor has a **Suggest tags** button below the tags input for
  members (not viewers). It calls
  `GET /v1/workspaces/{tenant}/documents/{id}/tag-suggestions?limit=3` and
  shows existing workspace tags as accept/reject chips. Accepting a chip
  appends the tag name to the tags input (normal save/autosave applies);
  rejecting dismisses it locally. Existing tags are never removed or changed
  automatically and no tagging happens in the background (ADR
  [0046](decisions/0046-local-tag-suggestions.md)).
- Suggestions use only the local CPU embedding model
  `intfloat/multilingual-e5-small`; no external AI provider, credential,
  budget or network call is involved. The note vector reuses current chunk
  embeddings when semantic indexing is in sync, otherwise the title and a
  plaintext excerpt are embedded on demand. Tag vectors prefer centroids of
  notes already carrying the tag when semantic indexing is enabled, falling
  back to cached `topic: <tag>` name embeddings (`tag_embeddings`). Only tags
  not already on the note are returned, ranked by cosine similarity with
  model-calibrated thresholds (top 3 by default).
- If the local model is unavailable the response is `degraded: true` with an
  `embedding-unavailable` reason and the UI shows an unavailable message; the
  note is unaffected. On-demand local embeddings are recorded in `ai_usage`
  with feature `tag_suggestion`, estimated tokens and zero cost.

## PARA structure, Archive and distillation

- Spaces carry PARA metadata (ADR [0048](decisions/0048-para-code-workflow.md)):
  `kind` (`project`, `area`, `resource`, `archive`), `outcome`, `status`
  (`active`, `paused`, `completed`), `due_date` and `archived_at`. The Spaces
  panel can create projects with outcome/due date, shows kind/status badges,
  archives/unarchives spaces, offers a **Show archived spaces** toggle (with
  **Unarchive** and confirmed **Delete permanently** for archived spaces, which
  removes the space and moves its notes to the Inbox; ADR
  [0049](decisions/0049-permanent-delete-archived-spaces.md)), and offers
  **Add PARA spaces** (idempotent
  Projects/Areas/Resources/Archive starter spaces created with names
  localized to the caller's language via `?locale=<code>`, falling back to
  the saved preference then English; archived spaces of a PARA kind are
  restored instead of duplicated so the action keeps working, and the panel
  reports when spaces are ready or already exist). `GET /spaces` hides
  archived spaces unless `include_archived=true`.
- Notes have a non-destructive `archived_at` (editor **Archive note** /
  **Unarchive note**), excluded from default document lists, search and the
  workspace graph; list filters accept `archived=include|only`,
  `has_summary`, `space_kind` and `space_status`.
- **Distill:** the editor has a highlight mark (toolbar and `==text==`
  input), a **Summary / key points** textarea saved with the note (also
  settable via `POST /documents/{id}/summary` and from the AI assistant's
  summarize result with **Save as note summary**), and a **Source URL** field.
  Summaries are shown in lists/shared notes and included in Markdown export.
- **Express:** **Export Markdown** downloads the note as `.md` (title,
  summary/source, headings, marks, links, wiki links, image captions, lists,
  tasks, quotes, code). A **Share link** panel creates read-only links
  (`/share/{token}`) with optional expiry, copy and revoke; the public page
  renders the snapshot without sign-in until revoked/expired.
- **Smart lists:** the Notes view offers Active, Projects, Areas, Resources,
  Distilled notes and Archive filters with counts from
  `GET /v1/workspaces/{tenant}/smart-lists`.

## AI assistance in the editor

- AI is bring-your-own and disabled unless the workspace allows it and the
  user selects a configured provider configuration (ADR
  [0005](decisions/0005-byo-ai-usage-ledger.md)). Without one, AI actions are
  unavailable and editing/search still work.
- Actions: summarize, suggest title, suggest tags, suggest links, continue
  writing, turn selection into checklist, extract next steps.
- Every action requires an explicit user trigger. No automatic rewriting,
  auto-tagging or background edits. No AI on save, capture or document open.
- Before or with an action, the user can choose the provider/model and
  reasoning level (from available capabilities); defaults come from user or
  tenant settings. Show which provider/model will receive the text.
- Results appear as suggestions with accept/reject, and accepted changes are
  recorded as normal document edits attributed to the user. Usage (tokens
  and estimated cost) is recorded in the AI ledger and shown in usage
  settings; no prompt or response text is stored there.
- Where output is grounded in the tenant's notes, show source links to the
  blocks/documents used.

## Accessibility and keyboard

- ProseMirror/TipTap editing must be fully keyboard-operable: formatting,
  list/heading shortcuts, link/image insertion and leaving the editor.
- Toolbar buttons expose accessible names and `aria-pressed`; the editable
  region is a labelled multiline textbox.
- Focus never jumps when realtime updates or suggestions arrive.
- Reduced motion disables animated presence cursors and block transitions.
- Save status uses a polite live region.

## Testing

- Schema tests: legacy BlockNote blocks → v2 ProseMirror conversion, v2
  validation/normalisation, plaintext extraction and plaintext capture.
- Extension tests: attachment image rendering/parsing through the proxy,
  task lists, headings, marks and links; wikiLink node rendering (resolved
  anchor/workspace URL, unresolved span), parsing and round-trip; picker
  search/exclude-current/insert-node flow.
- Surface tests: editor render, toolbar, inline image insertion from upload,
  read-only mode.
- Save/collision/offline tests with API stubs; realtime snapshot/load tests
  with `doc` payloads and Yjs round-trips (including image attrs).
- Live verification on `secondbrain-test` covers migration, inline image,
  and collaborative snapshot.

## Open decisions

- Commenting/mentions scope beyond wiki links.
- Slash-command menu on top of TipTap.
- Creating a new note directly from the note-link picker.
- Comments/suggestions and AI suggestion nodes in the editor.
