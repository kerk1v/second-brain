# 0058 — Attachment uploads and downloads go through the API only

- Status: Accepted; implemented
- Date: 2026-12-23
- Deciders: repository owner (kerk1v)

## Context

Attachment bytes previously moved between the browser and object storage
using presigned URLs: the API issued a presigned `PUT` for uploads and
presigned `GET` URLs (`download_url`, `preview_url`) for downloads and
previews. That required bucket CORS for every app origin, exposed storage
endpoints and object keys to the browser, and produced the CORS failure fixed
by ADR [0057](0057-attachment-upload-fallback-and-cors.md). The owner asked
that both uploads and downloads to the bucket be managed by the API, not
directly from the browser.

## Decision

- **Single API upload endpoint.** `POST /v1/workspaces/{tenant}/attachments`
  accepts the raw file body with `filename` (query), optional `document_id`
  (query) and the file `Content-Type` header. The API authenticates a member,
  resolves the canonical content type (extension fallback for empty or
  generic types), rejects empty/oversized/unsupported/unowned-document/
  over-quota uploads, writes the object with the server-side storage client,
  marks the attachment `ready` with its SHA-256 and enqueues `attachment.ready`
  for preview generation. Returns `AttachmentOut` (`201`).
- **No presigned URLs anywhere.** `POST /attachments/presign`,
  `POST /attachments/{id}/confirm` and `PUT /attachments/{id}/content` are
  removed, as are the storage client's presign helpers and the presign TTL /
  signing endpoint settings. `AttachmentOut` no longer contains
  `download_url` or `preview_url` (only `has_preview`); no response contains a
  bucket URL.
- **Downloads and previews are API proxies.** `GET .../attachments/{id}/content`
  (inline, safe inline types only), `GET .../attachments/{id}/download`
  (attachment disposition, sandboxed CSP for active types) and the new
  `GET .../attachments/{id}/preview` (generated raster preview) all stream
  bytes through the API after workspace role checks. The Next.js BFF proxies
  them for the browser. The web app builds these URLs from workspace and
  attachment ids.
- **Web upload.** `uploadAttachment` sends the file bytes to the BFF path for
  the API endpoint (query metadata + `Content-Type`), with no direct bucket
  request, no presign round trip and no fallback branch. The Attachments
  panel and the editor share it.
- **Transport limits.** Uploads pass through the Next.js BFF and API; the
  100 MB attachment limit still applies and is enforced twice (web before
  sending, API on the body length). Bucket CORS is no longer needed by the
  app.

## Consequences

- The browser never learns bucket hostnames, object keys or credentials, and
  storage CORS configuration cannot break uploads.
- Uploads and downloads consume API/BFF bandwidth and request duration for
  the file size; for the 100 MB ceiling the BFF buffers the body in memory
  (same as the previous API fallback). A future streaming upload endpoint can
  replace the body buffering without changing the client contract.
- `head_object` and presign helpers in the storage module are removed; the
  storage client is now used only server-side (`put_object`, `get_object`,
  `delete_object`).
- ADR 0057 (bucket CORS + authenticated fallback) is superseded by this
  decision; the CORS rule on the test bucket is harmless and can be removed.

## Verification

- Backend tests: upload creates the object server-side, sets `sha256`,
  `status=ready`, emits one `attachment.ready` event; validation (415
  unsupported type, 422 empty file, 413 too large, 409 quota, 404 missing
  document), tenant isolation and viewer upload denial; preview generation and
  `GET /preview` return PNG with auth/headers; download/content proxies keep
  their headers; presign/confirm/PUT endpoints return 404/405 and responses
  contain no bucket URLs.
- Web tests: upload posts one request to
  `/api/backend/v1/workspaces/{ws}/attachments?filename=...&document_id=...`
  with the raw file body and resolved content type; unsupported types make no
  request; API errors and network failures map to upload errors; panel
  downloads and previews use API proxy URLs.
- Full API `ruff`/`pytest`, web `tsc`/`eslint`/`vitest`/`build`; live
  verification on `secondbrain-test` (drag-and-drop upload and download).
