# Attachments

**Status:** Phase 2 upload, preview and Silo storage implemented (ADR
[0016](decisions/0016-attachments-silo-limits-scanning.md)); document
summaries and editor image resizing/captions added in ADR
[0044](decisions/0044-resizable-images-captions-document-summaries.md);
expanded allowlist, drag-and-drop and inline file cards added in ADR
[0050](decisions/0050-drag-drop-attachments-file-cards.md); attachment
malware scanning in a separate ClamAV container added in ADR
[0064](decisions/0064-attachment-virus-scanning.md).

Attachments will be stored in a **new S3 bucket in the existing Silo deployment**.
PostgreSQL stores metadata only. The Silo S3 endpoint, region and access-key
provisioning mechanics are verified during implementation.

## Bucket and key layout

- One private bucket per environment named `secondbrain-<environment>`
  (Phase 2 test bucket: **`secondbrain-test`**; later `secondbrain-staging`,
  `secondbrain-prod`).
- **Object versioning is off** in `secondbrain-test` (ADR 0016): deleted
  objects are removed immediately. Lifecycle rules abort incomplete multipart
  uploads and expire export bundles.
- No public access. Block public ACLs and public bucket policies.
- Object keys are tenant-prefixed and never derived solely from a filename:

```text
tenant/<tenant_id>/attachments/<attachment_id>/original/<sanitized-filename>
tenant/<tenant_id>/attachments/<attachment_id>/previews/<variant>.png
tenant/<tenant_id>/exports/<export_id>/bundle.zip
```

- Sanitized filename in the key is for humans only; the attachment ID is the
  identity. Keys are generated server-side; clients never choose a key.
- **Display filenames keep Unicode.** The name stored in
  `attachments.filename` and returned by the API preserves accents, umlauts
  and other non-ASCII characters (for example `Informe técnico — año.pdf` or
  `日本語のノート.pdf`); only path components, control characters and
  surrounding whitespace are removed (NFC normalized, max 200 characters).
- **Object keys stay ASCII-safe.** The key filename folds diacritics to base
  letters and transliterates special letters (`résumé.pdf` →
  `resume.pdf`, `Überblick Größe.pdf` → `Uberblick_Grosse.pdf`), replaces
  spaces and other unsafe characters with underscores, and falls back to
  `file.<ext>` when the stem has no ASCII characters (`日本語.pdf` →
  `file.pdf`).
- **Downloads carry the original name.** `Content-Disposition` on `/download`
  and `/content` uses an ASCII `filename` fallback plus RFC 5987
  `filename*=UTF-8''<percent-encoded>` so browsers save or display the
  accented/non-latin filename.

## Upload flow (API only, ADR [0058](decisions/0058-attachments-via-api-only.md))

1. Client sends the file bytes to `POST /v1/workspaces/{tenant}/attachments`
   with `filename` and optional `document_id` query parameters and the file
   `Content-Type` header (through the Next.js BFF; no presign step and no
   direct browser access to object storage).
2. API validates authentication, tenant membership and edit permission,
   resolves the canonical content type (extension fallback for empty or
   generic types), checks the size limit, allowed MIME types, document
   ownership and the storage quota, writes the original object to storage
   with the server-side storage client and, for potentially malicious types
   (see Malware scanning below), scans it in the separate ClamAV container
   before it can become `ready`. Clean images get a PNG thumbnail at
   `tenant/<tenant_id>/attachments/<attachment_id>/previews/512.png` for
   previewable image types (PNG, JPEG, GIF, WebP, AVIF, BMP); the API records
   the SHA-256 and `preview_key`, marks the attachment `ready` and enqueues
   an `attachment.ready` outbox event. If thumbnail generation fails (for
   example a damaged image), the upload still succeeds without a preview and
   the worker activity records the failure. Text-only types skip scanning.
3. Failure (unsupported type, empty or oversized body, quota, missing
   document) returns a problem and stores nothing. `POST /presign`,
   `POST /{id}/confirm` and `PUT /{id}/content` no longer exist.
4. The editor replaces the placeholder with the rendered attachment. Failure
   gives a retry/remove action.
5. Object-storage buckets do not need CORS rules for the app origin any more;
   the browser never talks to the bucket.

### Malware scanning (ADR 0064)

Implemented with a **separate ClamAV container** (`secondbrain-clamav`
Deployment/Service in `fleet/secondbrain-test/clamav.yaml` and the `clamav`
service in `infra/compose/docker-compose.yml`). The API talks to clamd over
its `zINSTREAM` TCP protocol; antivirus code is not loaded into the API
process. `CLAMAV_HOST`/`CLAMAV_PORT` configure the client, and
`APP_ENV=production` refuses to start without `CLAMAV_HOST`.

- **Selective scanning:** plain-text formats (`text/plain`, `text/markdown`,
  `text/csv`, `application/json`; source code is stored as `text/plain`) are
  not scanned. Everything else on the allowlist is scanned: PDF, RTF, EPUB,
  OOXML (DOCX/XLSX/PPTX), OpenDocument, iWork, XML, HTML, SVG, raster
  images, audio and video. Text-only uploads skip the scanner completely.
- **Upload flow:** after the object is stored, a scannable upload moves to
  `scanning` while the API sends the bytes to ClamAV. Clean files continue
  to the normal `ready` flow (thumbnail, `attachment.ready` event).
  Infected files are **deleted immediately** from object storage and the
  attachment row is removed — there is **no quarantine**, no kept object
  and no `quarantined` status. The API returns `422 malware-detected`
  ("This file contains malware and was deleted."), writes an audited
  `attachment.malware_detected` event (filename, content type, size,
  signature) and the Attachments panel/editor show the translated message to
  the uploader. A scanner error or timeout fails closed: the object and row
  are removed and the API returns `503 scanning-unavailable` ("Virus
  scanning is unavailable. The file was not saved; try again later.").
- **Import:** ZIP import scans every scannable attachment before writing
  anything; an infected file rejects the whole import with `422
  malware-detected` (audited) and no partial workspace/notes/objects are
  written. Scanner failures reject with `503`.
- **Scanner container:** ClamAV 1.5.5 unprivileged image on port `3310`,
  2 GiB signature PVC, daily FreshClam checks, `StreamMaxLength 128M`,
  `MaxFileSize 128M`, `MaxScanSize 512M`, `MaxThreads 8` and
  `ConcurrentDatabaseReload no` (100 MB attachment limit). Memory use is
  roughly 1–4 GiB.
- Existing attachments uploaded before scanning was enabled are not
  retroactively rescanned.
- Incomplete uploads are cleaned by lifecycle rules and a periodic job.

## Download and preview

- Downloads, inline content and previews are served only by the API (proxied
  by the Next.js BFF): `GET .../attachments/{id}/download`,
  `GET .../attachments/{id}/content` and `GET .../attachments/{id}/preview`.
  No presigned storage URLs are issued or returned in attachment responses.
- Inline file cards in the editor download through the authenticated proxy
  `GET /v1/workspaces/{tenant}/attachments/{id}/download` (the Next.js BFF
  forwards `content-disposition`, `x-content-type-options` and
  `content-security-policy`). It serves any ready attachment with
  `Content-Disposition: attachment`; active types (SVG, HTML) are forced to
  `application/octet-stream` and sent with `Content-Security-Policy: sandbox`.
- `GET .../attachments/{id}/content` remains the inline proxy and serves only
  safe inline types (PNG, JPEG, GIF, WebP, AVIF, BMP and PDF).
- Images in the Attachments panel use the generated thumbnail, not the
  original bytes, and are rendered with their intrinsic aspect ratio preserved
  (`h-auto`, `w-auto`, `max-w-full`, `max-h-48`, `object-contain`,
  `self-start` so the column flex container does not stretch them). The
  editor inserts images through the content proxy.
- Thumbnails are at most 512 px on either side, are never upscaled or
  cropped, and apply EXIF orientation before scaling so rotated phone photos
  keep their displayed portrait or landscape shape. The worker activity
  remains as a backfill for images uploaded before upload-time thumbnails
  existed.
- User-uploaded SVG/HTML must never be served inline in the app origin with
  script execution; serve with restrictive headers or a separate sandboxed
  origin and `Content-Security-Policy: sandbox`. Verify behavior in tests.
- Thumbnails are generated synchronously during upload and written under the
  same tenant prefix as the original (ADR 0059). The worker preview workflow
  remains as a backfill path for older rows and returns `exists` when the
  upload already stored the thumbnail.
- ZIP export/import (ADR [0062](decisions/0062-export-import-zip.md)) places
  attachment originals in each workspace folder's `Attachments/` directory
  and restores them as new attachment rows with generated thumbnails; see
  the export format in ADR 0062.

## Document summaries

- Attachments that are documents — **PDF** (via the pure-Python `pypdf`
  library), plain text, Markdown, DOCX, PPTX and ODT — can be summarized.
  Text is extracted locally on demand with page/character caps; extracted text
  is not stored. Extracted text, prompt excerpts, filenames and provider
  output are sanitized to remove NUL/C0 control characters and invalid
  Unicode before being stored or sent, because PDF extraction can yield
  `\u0000` and PostgreSQL text/JSONB rejects it.
- In the Attachments panel summaries start **collapsed** and expand on click
  of the Show summary toggle (`aria-expanded`); a freshly generated summary
  expands automatically. Viewers can expand existing summaries but get no
  summarize or regenerate action.
- Summaries are **explicit user actions** ("Summarize document" in the
  Attachments panel). They reuse the workspace AI assistant configuration:
  the assistant must be enabled, the user must not have opted out, a tenant or
  personal provider credential must exist, provider/model/reasoning are
  validated against the registry and price catalog, budgets and the per-minute
  rate limit apply. Nothing is sent to a provider automatically.
- The Next.js BFF exchanges a one-use, short-lived `attachment_summary_sessions`
  row for the decrypted provider key and calls the provider with the Vercel AI
  SDK; the browser never sees keys. A bounded excerpt (head and tail for long
  documents) is sent with a prompt treating document text as untrusted data.
  AI SDK v7 disallows `system` messages inside `messages`, so the BFF passes
  the system prompt through the `instructions` option and only user messages
  in `messages`.
- The summary (`summary`, `summary_status`, `summary_provider`,
  `summary_model`, `summary_generated_at`) is stored on the `attachments` row,
  shown under the document in the Attachments panel, and can be regenerated.
  Every call writes an `ai_usage` row with `feature = 'attachment_summary'`
  (tokens and estimated cost, no document text). `attachment_summary_sessions`
  is tenant-scoped with forced RLS and expires automatically.

## Limits and quotas

Decided defaults (ADR 0016), configurable per tenant by operators:

| Limit | Default |
| --- | --- |
| Max single attachment | 100 MB (lower for certain types where justified) |
| Allowed types | Explicit allowlist (ADR [0050](decisions/0050-drag-drop-attachments-file-cards.md)): inline images PNG/JPEG/GIF/WebP/AVIF/BMP; file-card images HEIC/HEIF/TIFF; PDF, TXT, Markdown, DOCX, XLSX, PPTX, ODT, ODS, ODP, CSV, JSON, XML, RTF, EPUB, Pages, Numbers, Keynote; audio MP3/M4A/WAV/OGG/FLAC; video MP4/WebM/MOV; source code PY/TS/JS/GO/RS/JAVA/C/H/SQL/YML/YAML/TOML/SH/CSS (stored as `text/plain`); SVG and HTML accepted as downloadable-only. No executables, archives, calendars, contacts or e-mail files |
| Storage quota | Set by the owner's plan and summed across all workspaces owned by that user (ADR [0053](decisions/0053-user-owned-plans.md)) |
| Upload rate limit | Per user and per tenant |

Limits are enforced server-side on upload. Exceeding a quota returns a clear
error with current usage.

The upload endpoint resolves the canonical content type from the filename
extension when the client sends an empty type or `application/octet-stream`
(browsers do this for code files and several document formats). Unknown
extensions and types outside the allowlist return `415`. The web client
applies the same extension fallback before uploading.

## Lifecycle and deletion

- Deleting an attachment sets `deleted_at`; the object is removed after the
  grace window by a purge job.
- Deleting a document with attachments follows the same retention and purge
  rules.
- Tenant purge deletes every object under `tenant/<tenant_id>/`, verifies
  deletion, then removes metadata rows; audit records the completion.
- Lifecycle rule aborts incomplete multipart uploads.
- Export bundles have an expiry and are deleted by lifecycle rule and a job.
- Bucket versioning, if enabled in Silo, must align with purge so deleted
  tenant data is actually removed; decide before launch.

## Security

- Least-privilege S3 credentials for the API and workers; separate roles for
  read/write where practical. The web app never holds bucket credentials.
- Attachment bytes move only between the browser, the BFF and the API; the API
  talks to object storage with server-side credentials and issues no
  presigned URLs (ADR [0058](decisions/0058-attachments-via-api-only.md)).
- SVG and HTML are accepted only as downloads: never via `/content` inline,
  and `/download` forces `application/octet-stream`, `Content-Disposition:
  attachment`, `X-Content-Type-Options: nosniff` and
  `Content-Security-Policy: sandbox`.
- **Virus scanning (ADR [0064](decisions/0064-attachment-virus-scanning.md)):**
  potentially malicious attachments are scanned in the separate ClamAV
  container before becoming `ready`; infected files are deleted immediately
  and never quarantined, and the uploader receives a translated error. If
  the scanner is unavailable, scannable uploads/imports are rejected rather
  than stored unscanned.
- MIME type is validated by content inspection, not only the client-supplied
  header.
- SHA-256 checksum recorded on confirm; optional deduplication within a
  tenant only (never across tenants, to avoid existence leaks).
- Audit log records uploads, deletions, admin downloads and
  `attachment.malware_detected` events (filename/content type/signature
  metadata); no file bytes or scanned content in logs.

## Observability

Metrics: upload success/failure, scan latency and failures, preview backlog,
storage used per tenant, quota rejections, orphaned pending uploads. Malware
detections are also recorded as the structured `attachment.malware_detected`
audit event and a warning log; no filenames or file contents in telemetry
beyond audit metadata/attachment IDs.

## Testing

- Upload/download/proxy tests through the API with a fake or local
  S3-compatible storage client (MinIO or Silo test instance).
- Tenant isolation: URL for tenant A cannot be used to read tenant B's
  object; keys are tenant-prefixed and asserted.
- Quota, size and MIME validation tests, including mismatched content type.
- Scan clean/infected/error paths, selective type scanning and immediate
  deletion of infected uploads/imports (ADR
  [0064](decisions/0064-attachment-virus-scanning.md)).
- Sandboxed/attachment delivery headers for SVG and other active types.
- Lifecycle purge tests for deleted attachments and tenant purge.
- Inline-rendering security test for SVG/HTML attachments.

## Bottleneck assessment

Hetzner Object Storage limits (750 requests/s per bucket and per source IP,
256 parallel TCP sessions per source IP, 10 Gbit/s per bucket, 100 TB and
50M objects per bucket) versus the application's proxy/buffering and boto3
connection pool at 50–100 users are analysed in
[object-storage-bottleneck.md](object-storage-bottleneck.md). At the
projected scale object storage is not the bottleneck; the API/BFF memory
buffering for large attachments and in-memory ZIP import/export are the first
limits.

## Open decisions

- Silo S3 endpoint, region, bucket policy and access-key provisioning
  mechanics: documented in [silo-setup.md](silo-setup.md) (bucket
  `secondbrain-test`, user/access key `secondbrain-test`, policy
  `secondbrain-test-only`; no open decision remains).
- Presigned-URL hardening (ADR [0022](decisions/0022-s3-hardening-deferred-phase6.md))
  is no longer needed: presigned URLs were removed in ADR 0058.
- Whether large text/PDF extraction feeds search (scope and privacy).
- Deduplication policy and whether exports include originals for all roles.
