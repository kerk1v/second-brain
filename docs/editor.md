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
- **Images are inline nodes backed by attachments.** Node attrs:
  `attachmentId`, `src` (null for new images), `alt`, `title`, optional
  `width`/`height`. The rendered `src` is derived at display time from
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
| Paragraph, heading (1–4) | Structured text. |
| Bullet list, ordered list, task list | Lists and checklists (task items carry `checked`). |
| Blockquote, code block, horizontal rule | Quotes, code, dividers. |
| Link, bold, italic, underline, strike, code | Inline marks. |
| Image (inline) | Attachment-backed image inserted at the cursor; rendered from the attachment content proxy. |

Future custom nodes (callouts, wiki-link inline nodes, AI suggestions) are
additive and must degrade to readable text for older clients.

## Editing experience

- WYSIWYG toolbar with marks, headings, lists, quote, code block, divider,
  link, insert image, undo/redo; aria-pressed state reflects the selection.
- Images can be inserted at the cursor, pasted from the clipboard or dropped
  onto the editor. Each image uploads through the existing attachment
  presign → PUT → confirm flow linked to the current document and is inserted
  as an inline node with the returned `attachmentId`.
- Markdown-style input shortcuts come from TipTap StarterKit (headings, lists,
  blockquote, code block); task lists from `@tiptap/extension-list`.
- Wiki links `[[Title]]` are extracted from plaintext on save (picker UI is a
  later enhancement).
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
  `restore`, `import`).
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

- Typing `[[` opens a tenant-scoped picker of documents; selecting one creates
  a wiki link block/inline mention. If the title does not exist, the user can
  create the target document.
- Links are resolved by document ID when available; a title-only link is
  resolved on save and recorded in `document_links`.
- Backlinks panel lists documents in the same tenant linking to the current
  note. Deleted targets show as unresolved, not as errors.
- Link extraction ignores code blocks and plain URLs unless explicitly tagged.

## Attachments in the editor

- Images render inline (`alt`/`title` from the filename or caption) through
  the authenticated content proxy; the attachment is linked to the document.
- Allowed image types are PNG, JPEG, GIF and WebP (SVG is rejected); files
  over the attachment limit fail with a visible error. Pasted/dropped images
  are uploaded as attachments, never stored as base64 in JSONB.
- Other files (PDF, Office, text) use the Attachments panel.
- Failed image uploads show an inline error; the document is unchanged.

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
  task lists, headings, marks and links.
- Surface tests: editor render, toolbar, inline image insertion from upload,
  read-only mode.
- Save/collision/offline tests with API stubs; realtime snapshot/load tests
  with `doc` payloads and Yjs round-trips (including image attrs).
- Live verification on `secondbrain-test` covers migration, inline image,
  and collaborative snapshot.

## Open decisions

- Commenting/mentions scope beyond wiki links.
- Slash-command menu and wiki-link picker UI on top of TipTap.
- Comments/suggestions and AI suggestion nodes in the editor.
