# 0059 — Attachment thumbnails generated at upload and displayed at their aspect ratio

- Status: Accepted; implemented
- Date: 2026-12-23
- Deciders: repository owner (kerk1v)

## Context

Attachment previews were generated only by the asynchronous
`attachment.ready` Temporal workflow that runs after upload. Until that
worked, or for images whose preview failed earlier, the Attachments panel fell
back to the full original image. The panel also rendered image previews with
`max-h-48 w-auto` inside a column flex container: flex `align-items: stretch`
widened the image to the container while the max height capped its height,
distorting the aspect ratio instead of showing a thumbnail. The owner asked to
fix the aspect ratio, use a thumbnail in the panel, and generate the thumbnail
when uploading, storing it in the bucket with the original file.

## Decision

- **Generate the thumbnail during upload.** For previewable image types
  (PNG, JPEG, GIF, WebP, AVIF, BMP) `POST /v1/workspaces/{tenant}/attachments`
  builds a PNG thumbnail (max 512 px on either side) while storing the
  original, writes it to
  `tenant/<tenant_id>/attachments/<attachment_id>/previews/512.png` with the
  server-side storage client, sets `preview_key` on the attachment row before
  marking it `ready`, and returns `has_preview: true` in the upload response.
  The upload never depends on the worker for a thumbnail.
- **Aspect ratio is preserved.** `make_preview` applies EXIF orientation and
  uses Pillow's `thumbnail` (downscale only, no crop, no upscale). The
  Attachments panel renders the thumbnail with `h-auto`, `w-auto`,
  `max-w-full`, `max-h-48`, `self-start` and `object-contain`, so the column
  flex container cannot stretch it and no crop is applied.
- **Failures are non-fatal.** If a file declares an image type but Pillow
  cannot decode it, or thumbnail storage fails, the original upload still
  succeeds as a ready attachment without a preview. The preview activity
  catches the same failures and returns `{"status": "failed"}` instead of
  retrying forever.
- **Worker stays as backfill.** The `attachment.ready` event and
  `AttachmentPreviewWorkflow` remain for attachments uploaded before this
  change; the activity returns `exists` when `preview_key` is already set and
  regenerates a missing thumbnail otherwise.
- **More inline image types get thumbnails.** `IMAGE_MIME_TYPES` adds
  `image/avif` and `image/bmp` so every image the panel displays inline uses
  a thumbnail rather than the original bytes.

## Consequences

- Image attachments have a thumbnail next to the original immediately after
  the upload request; the panel shows a correctly proportioned thumbnail and
  does not wait for the worker or download full-size originals.
- Uploads of image files do slightly more CPU work in the request and store
  one extra small PNG object per image. Thumbnails are not counted against
  the storage quota (only `size_bytes` of the original is counted).
- Existing attachments without a thumbnail are backfilled by the worker
  activity; no migration is required (`preview_key` already existed).

## Verification

- Backend tests: upload stores `previews/512.png` and returns
  `has_preview: true`; portrait and EXIF-rotated images keep their ratio;
  BMP uploads get thumbnails; damaged images upload without a thumbnail and
  the activity returns `failed`; non-images skip; the activity backfills legacy
  rows and returns `exists` on repeat.
- Web tests: panel image uses the `/preview` proxy URL and the
  aspect-ratio-preserving classes.
- Full API `ruff`/`pytest`, web `tsc`/`eslint`/`vitest`/`build`; live check on
  `secondbrain-test`.
