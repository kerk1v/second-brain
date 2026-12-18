# Attachments

**Status:** proposed design. No bucket or upload code exists yet.

Attachments are stored in a **new S3 bucket in the existing Silo deployment**.
PostgreSQL stores metadata only. Verify Silo's S3 endpoint, region, auth
model and bucket creation process during implementation.

## Bucket and key layout

- One private bucket per environment (for example `second-brain-prod`,
  `second-brain-staging`, `second-brain-dev`); exact names follow the Silo
  naming convention.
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
   reporting progress in the editor.
4. Client calls confirm with the expected checksum/size.
5. API verifies the object exists, size matches, and marks status
   `uploaded` → `scanning`; an outbox event triggers scanning and preview
   generation workers.
6. When scanning passes, status becomes `ready`; the editor replaces the
   placeholder with the rendered attachment. Failure sets `quarantined` or
   `failed` and gives a retry/remove action.

Incomplete uploads are cleaned by lifecycle rules and a periodic job.

## Download and preview

- Downloads use short-lived presigned GET URLs issued after tenant and role
  checks; the API returns `Content-Disposition` with a safe filename.
- Images are rendered through resized previews, not original bytes, in the
  editor where possible.
- User-uploaded SVG/HTML must never be served inline in the app origin with
  script execution; serve with restrictive headers or a separate sandboxed
  origin and `Content-Security-Policy: sandbox`. Verify behavior in tests.
- Preview generation (image resizing, thumbnails, text extraction if added)
  runs in a worker and writes under the same tenant prefix.

## Limits and quotas

Proposed defaults, configurable per tenant by operators:

| Limit | Proposed default |
| --- | --- |
| Max single attachment | 100 MB (lower for certain types) |
| Allowed types | Common images, PDF, text/markdown, office documents; explicit allowlist |
| Workspace storage quota | Configurable per plan/tenant |
| Presigned URL TTL | 5–15 minutes |
| Upload rate limit | Per user and per tenant |

Limits are enforced server-side before issuing the URL and on confirm.
Exceeding a quota returns a clear error with current usage. Multipart part
sizes and concurrency are capped.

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
- Virus scanning runs before an attachment is marked `ready`; quarantined
  files are never served. Choose scanner (for example ClamAV in a worker) in
  an ADR.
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
- Scan pass/fail/quarantine transitions; quarantined download denied.
- Lifecycle purge tests for deleted attachments and tenant purge.
- Inline-rendering security test for SVG/HTML attachments.

## Open decisions

- Silo S3 specifics: endpoint, region, credentials, bucket policy, versioning.
- Virus scanner implementation and deployment location.
- Whether large text/PDF extraction feeds search (scope and privacy).
- Deduplication policy and whether exports include originals for all roles.
