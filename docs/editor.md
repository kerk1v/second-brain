# Editor (BlockNote)

**Status:** implemented (Phase 2 BlockNote editor; Phase 3 collaborative Yjs editing in [realtime.md](realtime.md)). The notes below describe the BlockNote wrapper and fallback behavior.

The document editor is built on **BlockNote**, a block-based editor for React.
The canonical saved representation is BlockNote's JSON document stored in
PostgreSQL (`documents.content jsonb`). Verify BlockNote's exact JSON shape,
package version and extension APIs against the pinned version when
implementation begins.

## Document model

- A document is a list of blocks. Each block has a stable ID, a type, props,
  inline content and optional children.
- Stored wrapper in `documents.content`:

```json
{
  "schema_version": 1,
  "blocks": [ ... BlockNote blocks ... ]
}
```

- Stable block IDs enable block-level links, backlinks, comments (future) and
  anchored AI suggestions.
- On every save, a deterministic extractor derives `plaintext`, outgoing
  `document_links` and a content hash for embedding freshness.

### Planned block types

Standard blocks from BlockNote (paragraphs, headings, lists, checklists,
quotes, code, dividers, images, tables) plus custom blocks:

| Block | Purpose |
| --- | --- |
| Callout | Highlighted note with an icon and tone; used sparingly. |
| Task item | Checkbox with optional due date, shown neutrally. |
| Wiki link / mention | Reference to another document in the same tenant, with title resolution and create-if-missing. |
| File / image attachment | References an attachment row; renders preview when ready. |
| AI suggestion | Non-destructive preview of suggested text, title, tags or links; accept/reject controls. |
| Focus timer (inline, optional) | Attaches an optional timer to the current note; never auto-starts. |

Custom blocks are additive and must degrade to readable text if a future
client does not understand them.

## Editing experience

- Slash menu with plain-language labels and keyboard navigation.
- Markdown-style input shortcuts (headings, lists, checklists, code) for fast
  capture without mouse use.
- Command palette for document actions (pin to Now, move to space, copy link,
  export Markdown, focus mode, version history).
- `/ai` or equivalent slash action opens an explicit AI request; output is
  inserted as a suggestion block, never directly into the document.
- Drag-and-drop or paste for images and files uploads through presigned URLs
  with visible per-file progress and retry.
- Undo/redo works per user; collaborative undo must not revert other users'
  edits (delegated to the Yjs binding/editor).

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

- Images render inline with alt text support; files render as cards with
  filename, size and download action.
- Uploading creates a pending attachment, shows progress, and replaces the
  placeholder on confirmation. Failed uploads can be retried or removed.
- Pasted images are stored as attachments, not base64 in JSONB.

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

- BlockNote/ProseMirror editing must be fully keyboard-operable: block
  insertion, selection, formatting, moving blocks and leaving the editor.
- Slash menu and mention picker follow combobox/listbox semantics with
  announcements.
- Focus never jumps when realtime updates or suggestions arrive.
- Reduced motion disables animated presence cursors and block transitions.
- Save status uses a polite live region.

## Testing

- Schema round-trip tests: BlockNote JSON -> storage -> renderer, including
  unknown blocks.
- Extractor tests for plaintext, links and hashes.
- Save/collision/offline tests using fake timers and an in-memory API stub.
- End-to-end typing, upload, slash-menu keyboard and screen-reader smoke
  tests with Playwright.
- Collaboration and offline merge tests once the realtime provider is chosen.

## Open decisions

- Realtime provider and Yjs binding specifics.
- Commenting/mentions scope beyond wiki links.
- BlockNote version and custom block schema freeze.
