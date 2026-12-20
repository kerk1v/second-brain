# 0031 — Editor: TipTap (ProseMirror) replaces BlockNote; content schema v2 with inline attachment images

- Status: Accepted; implemented (migration `0007_phase4_editor_v2`)
- Date: 2026-12-20
- Deciders: repository owner (kerk1v)

## Context

The repository owner found the Phase 2–4 BlockNote editor not WYSIWYG enough
and wants images inserted directly into the text. A comparison of options
(keep BlockNote and wire image blocks; TipTap/ProseMirror; Plate/Slate;
Lexical; Editor.js and markdown editors) was presented. BlockNote's image
block was never wired to the attachment pipeline, and its block-first model
gives a more Notion-like, less document-flow experience.

Constraints from the existing architecture:

- Live collaboration uses Yjs over a self-hosted Hocuspocus server in k3s
  (ADR [0020](0020-realtime-provider-self-hosted.md)) with debounced snapshots
  and offline merging (ADR [0021](0021-phase3-collaboration-presence-offline.md)).
- Attachments live in Silo S3 behind presigned URLs (600 s TTL) with a
  Pillow preview pipeline (ADR [0016](0016-attachments-silo-limits-scanning.md));
  SVG is not allowed.
- Notes, versions, exports, plaintext/embeddings/FTS, wiki links and tests are
  built around `{schema_version: 1, blocks: [...]}` BlockNote JSON.

## Options considered

1. Keep BlockNote and wire its image block / a custom inline image node.
2. Replace the editor with **TipTap 3 (ProseMirror)** + existing Hocuspocus
   collaboration (selected).
3. Plate.js (Slate) with Yjs collaboration.
4. Lexical with custom UI.
5. Editor.js / markdown-first editors (rejected: no inline images, weak
   collaboration or lossy structured content).

## Decision

- **Editor: TipTap 3 (ProseMirror)** in `apps/web`, replacing BlockNote
  (`@blocknote/*` removed). StarterKit essentials (headings, lists,
  blockquotes, code blocks, rules, links, underline, bold/italic/strike/code)
  plus task lists and a custom inline **image** node. A toolbar provides
  WYSIWYG controls (marks, headings, lists, quote, code block, link, insert
  image, undo/redo); images can be inserted at the cursor, pasted or dropped.
- **Images are inline nodes backed by attachments.** The node stores
  `attachmentId` (plus `alt`, `title`, optional width/height) — never a
  presigned URL. Uploads use the existing attachment presign → PUT → confirm
  flow linked to the current document. Rendering and access use a new
  authenticated proxy endpoint `GET /v1/workspaces/{tenant}/attachments/{id}/content`
  (same-origin through the Next.js BFF, so cookies authorise the `<img>` URL),
  serving only allowed image types with `Content-Disposition: inline`.
  Legacy externally-sourced `src` URLs remain representable but new images
  have an empty `src` and are resolved from `attachmentId`.
- **Content schema v2:**
  ```json
  { "schema_version": 2, "doc": { "type": "doc", "content": [ ... ProseMirror JSON ... ] } }
  ```
  `doc` is the canonical ProseMirror JSON (including inline image nodes and
  their attachment attributes). The API accepts v1 `blocks` payloads on write
  for compatibility and normalises them to v2; all reads return v2.
  Plaintext extraction, content hashing, wiki-link sync, versions, exports,
  search and embeddings operate on v2.
- **Migration:** `0007_phase4_editor_v2` converts existing `documents.content`
  and `document_versions.content` from BlockNote blocks to ProseMirror docs
  (paragraphs, headings, bullet/ordered/check lists, quotes, code blocks,
  dividers, images as inline image nodes, links, text styles; unknown blocks
  degrade to readable paragraph text), recomputes document content hashes,
  and clears `realtime_document_states` (BlockNote Yjs XML is not
  compatible with the ProseMirror binding). Realtime snapshots table is kept.
  A legacy converter (`app/documents/legacy_blocks.py`) remains for v1 write
  compatibility.
- **Realtime collaboration:** the Hocuspocus server replaces
  `@blocknote/server-util` with a ProseMirror/TipTap schema and
  `@tiptap/y-tiptap` conversions (`prosemirrorJSONToYXmlFragment`,
  `yXmlFragmentToProsemirrorJSON`). The Yjs fragment is `default` (TipTap
  convention). The snapshot/load API carries `doc` instead of `blocks`; the
  same HMAC signature, read-only viewer and stateless snapshot flow remain.
  The client uses `@tiptap/extension-collaboration` and
  `CollaborationCaret`, `y-indexeddb` and the existing token/room model;
  Focus Mode still hides carets by hiding caret rendering. The IndexedDB
  database name is versioned (`secondbrain-yjs-v2-…`) so stale BlockNote
  caches are not reused.
- **Offline drafts / capture** create v2 docs from plain text.

## Consequences

- Existing notes, versions and links are converted in place; every note's
  content hash changes once, so the first search/embedding pass can treat all
  notes as changed (re-embedding is opt-in and hash-based).
- Any client with an old BlockNote bundle open during rollout must reload;
  old Yjs rooms are reset server-side and clients seed from the converted doc.
- Image rendering no longer depends on presigned URL expiry; the proxy adds
  one authenticated API hop per image and supports browser caching.
- The editor chrome (toolbar, image insertion, keyboard shortcuts) is now
  ours to maintain; TipTap extensions are MIT/free and work with the existing
  self-hosted collaboration stack.
- BlockNote dependencies, styles and tests are removed.

## Verification

- Backend: v2 content validation/normalisation, plaintext extraction,
  content hashing; legacy v1→v2 conversion tests; migration 0007 conversion of
  documents and versions; realtime snapshot/load endpoints with `doc`;
  attachment content endpoint authorization, tenant isolation and type rules.
- Realtime service: unit tests for seeding/converting Yjs with ProseMirror
  JSON including image attachment attributes; existing token/auth/snapshot
  tests updated.
- Web: editor tests (toolbar actions, image upload → inline image node,
  metadata + content save payload v2), offline content helper, i18n parity;
  typecheck/lint/build.
- Live check on `secondbrain-test`: existing notes render in the TipTap
  editor, image insert via upload renders inline, collaborative edits merge
  and snapshot to a new version, semantic/graph features still work.
