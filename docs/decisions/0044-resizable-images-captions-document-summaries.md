# 0044 — Resizable images with captions and document summaries

- Status: Accepted; implementation in progress
- Date: 2026-12-21
- Deciders: repository owner (kerk1v)

## Context

The owner asked for three editor/attachment improvements:

1. attached images should be resizable in the editor;
2. images should support a caption in Atlassian Confluence style (a caption
   line directly under the image);
3. attachments that are documents (mainly PDF) should provide a summary.

The editor uses TipTap 3 with an inline attachment-backed `image` node
(ADR [0031](0031-editor-tiptap-images-v2.md)); the realtime server mirrors the
same node attributes for Yjs collaboration. Attachments are stored in Silo
S3 with metadata in Postgres, and AI features are bring-your-own,
explicitly triggered and recorded in the `ai_usage` ledger (ADR
[0005](0005-byo-ai-usage-ledger.md), ADR
[0036](0036-phase5-ai-scope-and-orchestration.md)).

## Decisions

### Resizable images and captions

- The inline `image` node gains two attributes:
  - `widthPercent` (integer 10–100 or null): the image width as a percentage
    of the editor column; null means natural size (max-width 100%).
  - `caption` (string, default empty): a short caption shown directly under
    the image, centered, muted and small (Confluence style).
- Both attributes are part of the ProseMirror schema in the web editor and
  the realtime server (`ServerAttachmentImage`) so Yjs round-trips them.
  Existing documents without attributes keep natural size and no caption.
- **Editor interaction:** a React NodeView renders the image inside an inline
  block wrapper. Selecting the image shows a drag handle at the bottom-right
  for pointer resizing (keeps aspect ratio by resizing width only) and
  accessible preset buttons **Small (25%)**, **Medium (50%)**, **Large (75%)**
  and **Original (100%)** with `aria-pressed` state. Width is clamped to
  10–100% and cannot exceed the editor column. When the node is selected and
  the editor is editable, an input under the image edits the caption (label
  "Image caption", placeholder "Add a caption"); otherwise a non-empty caption
  is shown as plain text. Read-only viewers see the image and caption without
  resize or caption controls.
- Captions are included in the derived `plaintext` (and therefore full-text
  search, hashes and previews) so searchable text matches what the reader
  sees. Serialized HTML carries `data-width-percent` and `data-caption`.
- Captions are not output as separate block nodes; keeping them as node
  attributes avoids breaking the inline image schema and Yjs compatibility.

### Document summaries for attachments

- A local, CPU-only **text extraction** step supports PDF (via `pypdf`),
  plain text, Markdown, DOCX, PPTX and ODT. Extraction is bounded (page and
  character caps); empty or unreadable documents return a clear error. No
  extracted text is stored in the database.
- **Summary generation is an explicit user action** ("Summarize document"
  button in the Attachments panel) and uses the workspace's configured
  bring-your-own AI provider, reusing the assistant settings and gating:
  the workspace AI assistant must be enabled, the user must not have opted
  out, a provider credential must exist (tenant or personal), the selected
  provider/model/reasoning is validated against the registry and price
  catalog, budgets (soft/hard) and the per-minute rate limit apply. When no
  provider is configured the UI explains that AI must be configured in
  Settings → AI; nothing is sent anywhere automatically.
- Text sent to the provider is trimmed to a bounded excerpt (head and tail
  when longer than the limit) with a system prompt that treats document text
  as untrusted data. The provider call happens in the Next.js BFF via the
  Vercel AI SDK (same pattern as the assistant), exchanging a short-lived
  one-use broker session for the decrypted provider key; the browser never
  sees provider keys.
- A successful summary is stored on the attachment (`summary`,
  `summary_status`, `summary_provider`, `summary_model`,
  `summary_generated_at`) and shown under the document in the Attachments
  panel with a "Regenerate summary" action for members. Every call writes an
  `ai_usage` row with `feature = 'attachment_summary'` (tokens and estimated
  cost, no document text).
- New tenant-scoped table `attachment_summary_sessions` (forced RLS) holds
  the one-use prompt/session state with an expiry and is removed with the
  attachment/tenant.

## Consequences

- Existing notes remain valid; images without `widthPercent`/`caption` render
  exactly as before. Collaborative editors preserve the new attributes.
- Image resizing is width-only and responsive (percentages), so it behaves
  on mobile and in any theme.
- Summaries require an enabled AI configuration and cost tokens in the
  user's/provider's account; the usage ledger makes this visible. Without
  AI, documents are still downloadable/previewable and users get a clear
  explanation instead of a silent failure.
- PDF extraction adds the pure-Python `pypdf` dependency; extraction runs on
  demand, not on upload, keeping uploads fast and AI usage sparing.

## Verification

- Backend tests: extraction of a PDF with text, plain text/Markdown and
  unsupported/empty documents; summary prepare/broker/complete flow with
  fake storage and provider transport assertions; usage ledger row with
  `attachment_summary`; budget/disabled/opt-out/viewer/tenant isolation
  denials; attachment response fields; caption plaintext; schema guard and
  RLS tests for the new table.
- Web tests: image node HTML round-trip includes width and caption; NodeView
  caption editing and resize presets update the document JSON; read-only
  mode hides controls; attachments panel summarize flow renders summary and
  errors; BFF summary route test with mocked provider; ten-locale message
  parity.
- Realtime tests: Yjs round-trip preserves `widthPercent` and `caption`.
- Full API `ruff`/`pytest`, web `tsc`/`eslint`/`vitest`/`build`, realtime
  tests; deployed to `secondbrain-test` and checked live.
