# Attachments

**Status:** Phase 2 upload, preview and Silo storage implemented (ADR
[0016](decisions/0016-attachments-silo-limits-scanning.md)); document
summaries and editor image resizing/captions added in ADR
[0044](decisions/0044-resizable-images-captions-document-summaries.md);
expanded allowlist, drag-and-drop and inline file cards added in ADR
[0050](decisions/0050-drag-drop-attachments-file-cards.md).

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

- Sanitized filename is for humans only; the attachment ID is the identity.
- Keys are generated server-side; clients never choose a key.

## Upload flow

1. Client requests an upload with filename, size, MIME type and optional
   document ID.
2. API validates authentication, tenant membership and edit permission,
   checks allowed MIME types and per-tenant storage quota, creates an
   `attachments` row with status `pending`, and returns a short-lived
   presigned upload URL plus required headers.
3. Client uploads directly to S3 (multipart for large files when supported),
   reporting progress in the editor. If the bucket blocks browser CORS or the
   direct PUT fails, the client falls back to `PUT
   /v1/workspaces/{tenant}/attachments/{attachment_id}/content`, which stores
   the bytes server-side through the storage client (ADR
   [0057](decisions/0057-attachment-upload-fallback-and-cors.md)).
   Object-storage buckets need a CORS rule for the app origin allowing `PUT`,
   `GET`, `HEAD` and the `content-type` header (required for Hetzner Object
   Storage; Silo had a server-wide rule).
4. Client calls confirm with the expected checksum/size.
5. API verifies the object exists, size matches, checks MIME/content
   inspection, and marks status `uploaded` → `ready`. An outbox event
   triggers preview generation for raster images.
6. The editor replaces the placeholder with the rendered attachment. Failure
   sets `failed` and gives a retry/remove action.

### Scanning (Phase 2 decision)

Virus scanning is **deferred in Phase 2** (ADR 0016); the `scanning` and
`quarantined` statuses remain reserved in the schema. Compensating controls:
strict MIME allowlist (no executables, archives or HTML), content-type
inspection, sandboxed/attachment delivery for active types (SVG and anything
not in the safe raster/image/PDF display path), short-lived presigned
URLs and test-only use of the public test namespace. Scanning must be enabled
before production launch (the scanner implementation is still to be chosen).

Incomplete uploads are cleaned by lifecycle rules and a periodic job.

## Download and preview

- Downloads use short-lived presigned GET URLs issued after tenant and role
  checks; the API returns `Content-Disposition` with a safe filename.
- Inline file cards in the editor download through the authenticated proxy
  `GET /v1/workspaces/{tenant}/attachments/{id}/download` (the Next.js BFF
  forwards `content-disposition`, `x-content-type-options` and
  `content-security-policy`). It serves any ready attachment with
  `Content-Disposition: attachment`; active types (SVG, HTML) are forced to
  `application/octet-stream` and sent with `Content-Security-Policy: sandbox`.
- `GET .../attachments/{id}/content` remains the inline proxy and serves only
  safe inline types (PNG, JPEG, GIF, WebP, AVIF, BMP and PDF).
- Images are rendered through resized previews, not original bytes, in the
  editor where possible.
- User-uploaded SVG/HTML must never be served inline in the app origin with
  script execution; serve with restrictive headers or a separate sandboxed
  origin and `Content-Security-Policy: sandbox`. Verify behavior in tests.
- Preview generation (image resizing, thumbnails, text extraction if added)
  runs in a worker and writes under the same tenant prefix.

## Document summaries

- Attachments that are documents — **PDF** (via the pure-Python `pypdf`
  library), plain text, Markdown, DOCX, PPTX and ODT — can be summarized.
  Text is extracted locally on demand with page/character caps; extracted text
  is not stored. Extracted text, prompt excerpts, filenames and provider
  output are sanitized to remove NUL/C0 control characters and invalid
  Unicode before being stored or sent, because PDF extraction can yield
  `\u0000` and PostgreSQL text/JSONB rejects it.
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
| Presigned URL TTL | 5–15 minutes |
| Upload rate limit | Per user and per tenant |

Limits are enforced server-side before issuing the URL and on confirm.
Exceeding a quota returns a clear error with current usage. Multipart part
sizes and concurrency are capped.

Presign resolves the canonical content type from the filename extension when
the client sends an empty type or `application/octet-stream` (browsers do
this for code files and several document formats). Unknown extensions and
types outside the allowlist return `415`. The web client applies the same
extension fallback before presigning.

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
- Presigned URLs are scoped to one object and short TTL; no wildcard keys.
- SVG and HTML are accepted only as downloads: never via `/content` inline,
  and `/download` forces `application/octet-stream`, `Content-Disposition:
  attachment`, `X-Content-Type-Options: nosniff` and
  `Content-Security-Policy: sandbox`.
- **Virus scanning is deferred in Phase 2** (ADR 0016): uploads are confirmed
  as `ready` without a scan. Compensating controls are strict MIME allowlist,
  content inspection, sandboxed/attachment delivery for active types and
  test-only data in the public test namespace. Scanning must be enabled
  before production launch; the scanner implementation is a follow-up
  decision.
- MIME type is validated by content inspection, not only the client-supplied
  header.
- SHA-256 checksum recorded on confirm; optional deduplication within a
  tenant only (never across tenants, to avoid existence leaks).
- Audit log records uploads, deletions, admin downloads and quarantine
  events; no file bytes in logs.

## Observability

Metrics: upload success/failure, scan latency and failures, preview backlog,
storage used per tenant, quota rejections, orphaned pending uploads. Never log
filenames or file contents in telemetry; attachment IDs are sufficient.

## Testing

- Presigned upload/download integration tests against a local S3-compatible
  endpoint (MinIO or Silo test instance).
- Tenant isolation: URL for tenant A cannot be used to read tenant B's
  object; keys are tenant-prefixed and asserted.
- Quota, size and MIME validation tests, including mismatched content type.
- Scan pass/fail/quarantine transitions (scanner is a later-phase
  implementation; states remain reserved).
- Sandboxed/attachment delivery headers for SVG and other active types.
- Lifecycle purge tests for deleted attachments and tenant purge.
- Inline-rendering security test for SVG/HTML attachments.

## Open decisions

- Silo S3 endpoint, region, bucket policy and access-key provisioning
  mechanics: documented in [silo-setup.md](silo-setup.md) (bucket
  `secondbrain-test`, user/access key `secondbrain-test`, policy
  `secondbrain-test-only`; no open decision remains).
- Presigned-URL hardening (delete objects on failed confirm, shorter download
  TTL 60–300 s, log query-string scrubbing, residual-risk documentation) is
  deferred to Phase 6 (ADR [0022](decisions/0022-s3-hardening-deferred-phase6.md)).
- Virus scanner implementation and deployment location; must be enabled
  before production launch.
- Whether large text/PDF extraction feeds search (scope and privacy).
- Deduplication policy and whether exports include originals for all roles.
