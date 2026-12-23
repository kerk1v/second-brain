# 0057 — Authenticated upload fallback and bucket CORS for attachments

- Status: Superseded by [0058](0058-attachments-via-api-only.md); implemented then replaced by API-only uploads/downloads
- Date: 2026-12-23
- Deciders: repository owner (kerk1v)

## Context

Browser uploads (drag-and-drop or picker in the note editor and the
Attachments panel) upload the file directly to object storage using the
presigned `PUT` URL returned by `POST /v1/workspaces/{tenant}/attachments/presign`.
After the test deployment moved to Hetzner Object Storage
(`hel1.your-objectstorage.com`, bucket `spainip-secondbrain-test`), the bucket
had no CORS configuration and its bucket policy denies non-allowlisted
principals; the browser preflight (`OPTIONS` with `Origin:
https://sb-test.kerkhoff.es`) returned `403`. The fetch failed with a network
error and the UI showed "Could not insert the attachment. Try again." for every
upload, including drops into the editor area.

## Decision

- **Bucket CORS.** The test bucket has a CORS rule allowing origin
  `https://sb-test.kerkhoff.es`, methods `PUT`, `GET`, `HEAD`, header
  `content-type`, exposing `ETag` (max age 3600). Hetzner applies bucket
  configuration with a propagation delay (the deployment notes report up to
  ~6 minutes), so CORS alone is not treated as a guarantee.
- **Authenticated upload fallback.** New endpoint
  `PUT /v1/workspaces/{tenant}/attachments/{attachment_id}/content` accepts the
  raw file bytes for a `pending` attachment row (member role; size and
  content-type must match the declared presign values), writes the object
  server-side through the storage client and returns `204`. The existing
  `confirm` step still verifies the stored object and marks the attachment
  `ready`. Rejections: `404` unknown/cross-tenant, `409` not pending, `422`
  size or content-type mismatch, `413` over the attachment limit.
- **Web upload flow.** `uploadAttachment` first attempts the presigned direct
  `PUT` (unchanged for large files when storage CORS works). If the direct
  request throws (network/CORS) or returns a non-OK response, it retries the
  same bytes through the Next.js BFF to the authenticated upload endpoint and
  then calls `confirm`. The Attachments panel reuses the same helper.
- **Docs/ops.** `docs/attachments.md` and `docs/deployment.md` document the
  CORS requirement and the fallback endpoint.

## Consequences

- Drag-and-drop and picker uploads work even when the object-storage bucket
  blocks browser CORS or is unreachable from the browser; storage credentials
  never reach the browser either way.
- Fallback uploads pass through the Next.js BFF and API, so they are bounded
  by the existing request/body handling and the 100 MB attachment limit.
- Direct-to-storage uploads remain the default path when CORS is configured.

## Verification

- API: `tests/test_attachment_file_cards.py` covers the fallback endpoint
  (content-type/size validation, viewer and cross-tenant denial, successful
  upload followed by confirm, refusal once ready).
- Web: `tests/attachment-upload.test.ts` covers the direct path, a rejected
  direct PUT with failing fallback, and a CORS-style `TypeError` on the direct
  PUT falling back to `/api/backend/.../attachments/{id}/content` before
  confirm; `tests/attachments-panel.test.tsx` uses the shared helper.
- Live: Playwright dropped a PNG into the editor on `secondbrain-test`; the
  upload completed (direct or fallback) and the image rendered from the
  authenticated content proxy.
