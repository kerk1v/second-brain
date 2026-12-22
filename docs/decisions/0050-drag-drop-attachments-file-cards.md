# 0050 — Drag-and-drop attachments and inline file cards

- Status: Accepted; implemented
- Date: 2026-12-22
- Deciders: repository owner (kerk1v)

## Context

Attachments could be uploaded from the Attachments panel and inserted into
the note as inline **images** only (PNG, JPEG, GIF, WebP). The user asked for
drag-and-drop for attachments and for non-image attachments to be insertable
into the text, shown as a file-type icon with the filename below. The user
selected the allowed file types before implementation.

## Decisions

- **Expanded allowlist (server and web).**
  - Inline images (also insertable in the editor): PNG, JPEG, GIF, WebP,
    AVIF, BMP.
  - File-card images: HEIC/HEIF, TIFF; SVG is downloadable only.
  - Documents: PDF, TXT, Markdown, DOCX, XLSX, PPTX, ODT, ODS, ODP, CSV,
    JSON, XML, RTF, EPUB, Pages, Numbers, Keynote.
  - Audio: MP3, M4A, WAV, OGG, FLAC (file cards only).
  - Video: MP4, WebM, MOV (file cards only; the existing 100 MB limit
    applies).
  - Source code: PY, TS, JS, GO, RS, JAVA, C, H, SQL, YML/YAML, TOML, SH,
    CSS — stored as `text/plain` so browsers never treat them as active
    content.
  - HTML/HTM and SVG are accepted as downloadable-only and are never served
    inline.
  - Archives, calendars, contacts and e-mail files are not allowed.
- **MIME fallback by extension.** Presign accepts an empty content type or
  `application/octet-stream` and resolves the canonical type from the
  filename extension; unknown extensions and unsupported types still return
  `415 unsupported-media-type`. The web client resolves the same way before
  presigning because browsers report empty types for code and several
  document formats.
- **Download-only types.** `GET /attachments/{id}/content` remains the
  inline proxy for safe inline types (safe raster images and PDF). A new
  `GET /attachments/{id}/download` streams any ready attachment with
  `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`; for
  active types (SVG, HTML) it forces `Content-Type: application/octet-stream`
  and adds `Content-Security-Policy: sandbox`. The Next.js BFF forwards
  `content-disposition`, `x-content-type-options` and
  `content-security-policy`.
- **Editor node `fileAttachment`** (inline, atom): attrs `attachmentId`,
  `filename`, `contentType`, `sizeBytes`. Its NodeView renders a compact card
  with a file-type icon (lucide) and the filename below; the filename is a
  download link through the authenticated download proxy. The node is added
  to `buildEditorExtensions` and mirrored by `ServerFileAttachment` in the
  realtime Yjs schema.
- **Generalized upload and insertion.** The editor insert hook uploads any
  allowed file through presign → PUT → confirm, then inserts an `image` node
  for inline-renderable images or a `fileAttachment` node otherwise. Paste,
  drop and the toolbar picker accept all allowed files; the toolbar label
  becomes "Insert image or file" and the hidden input lists every accepted
  extension and MIME type. The Attachments panel gains a drag-and-drop drop
  zone with a visible highlight and status text.
  The same flow applies in both the single-user and collaborative editors.
- **Plaintext and Markdown.** `fileAttachment` nodes contribute their
  filename to plaintext extraction (so notes remain searchable by attached
  file name) and render as `[filename](attachment:{id})` in Markdown export.
- **i18n.** Ten locales get the new strings (`editor.insertAttachment`,
  `editor.chooseFile`, `editor.fileUploadFailed`, `editor.downloadAttachment`,
  `editor.dropFiles`).

## Consequences

- Existing behavior tests change deliberately: SVG is now accepted for
  upload (downloadable only) instead of being rejected at presign; non-inline
  types still return 404 on `/content` and are served by `/download` with an
  attachment disposition.
- No database migration is needed; `attachments.content_type` already stores
  the canonical type.
- Yjs documents containing `fileAttachment` nodes require the updated
  realtime schema; API, web and realtime ship together.
- Virus scanning remains deferred (ADR 0016); the allowlist still excludes
  executables and archives, and active types are never served inline.

## Verification

- Backend tests: presign accepts the new types and an empty content type
  resolved by extension; archives/executables return 415; SVG and HTML are
  accepted but `/content` returns 404 while `/download` returns 200 with
  `application/octet-stream`, `Content-Disposition: attachment` and
  `Content-Security-Policy: sandbox`; PDF download uses `attachment`
  disposition; plaintext includes the filename; cross-tenant download is 404.
- Realtime test: Yjs round-trip preserves a `fileAttachment` node.
- Web tests: type resolution from extension, generic upload flow, paste/drop
  inserts an image node for images and a `fileAttachment` node for files, the
  card shows an icon and filename with a download link, the toolbar and panel
  inputs accept the expanded types, the Attachments panel accepts drops, and
  i18n key parity holds across the ten locales.
- Full API `ruff`/`pytest`, web `tsc`/`eslint`/`vitest`/`build`, realtime
  `typecheck`/`test`; deployed and verified live.
