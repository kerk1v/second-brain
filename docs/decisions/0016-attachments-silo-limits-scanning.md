# 0016 — Attachments: Silo bucket, limits and deferred scanning

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Phase 2 adds attachment upload/download through the existing Silo deployment.
Open questions: Q14 (Silo bucket specifics), Q24 (scanning), plus default
limits, MIME allowlist and quota. The owner chose to defer virus scanning for
Phase 2, so the remaining controls must be explicit.

## Options considered

1. Bucket naming and versioning: `secondbrain-test` (matching the namespace)
   vs `second-brain-test`; versioning on vs off.
2. Scanning: ClamAV worker now; external scanning service; defer scanning to a
   later phase.
3. Limits: 100 MB with images/PDF/text/Office allowlist vs 25 MB
   images/PDF/text only vs custom.

## Decision

### Bucket (Q14)

- Test bucket: **`secondbrain-test`**, private, **no object versioning**.
- One private bucket per environment later (`secondbrain-staging`,
  `secondbrain-prod`); same naming pattern.
- Object keys stay tenant-prefixed:
  `tenant/<tenant_id>/attachments/<attachment_id>/...`.
- Lifecycle rules abort incomplete multipart uploads and expire export
  bundles. Deletion removes objects immediately (no versions to purge);
  tenant purge still verifies empty tenant prefixes before removing metadata.
- Credentials are least-privilege S3 access keys created for this bucket,
  stored only as SealedSecrets; the browser never receives bucket credentials.

### Limits and allowlist

- Max single attachment: **100 MB** default (lower per type where justified),
  enforced before issuing the presigned URL and on confirm.
- MIME allowlist (initial): common images (`image/png`, `image/jpeg`,
  `image/gif`, `image/webp`), PDF, text/markdown/plain text, and Office
  documents (docx, xlsx, pptx, odt, ods, odp). Executables, archives and HTML
  are not allowed.
- Workspace storage quota: configurable per tenant/plan (see subscription
  tiers, ADR [0003](0003-saas-subscription-tiers.md)); over-quota rejects new
  uploads without deleting data.
- Presigned URL TTL 5–15 minutes; upload rate limits per user and tenant.

### Scanning (Q24)

**Defer virus scanning in Phase 2.** Uploads are confirmed and marked `ready`
without a virus scan. The `scanning`/`quarantined` states remain in the
schema for when scanning is enabled. Compensating controls during Phase 2:

- Strict MIME allowlist (no executables, archives or HTML) and content-type
  inspection on confirm.
- Untrusted or active content (notably SVG, and any type a browser could
  execute) is never served inline in the app origin: serve with
  `Content-Disposition: attachment`, a sandboxed origin, and
  `Content-Security-Policy: sandbox`.
- Previews are generated only for raster images via a worker; text/Office/PDF
  preview rendering is limited to safe display paths.
- No attachment is rendered as active content in the app; downloads use
  short-lived presigned URLs after role checks.
- The public test namespace is for test data only; do not upload private files.
- Before production launch, virus scanning must be enabled (ClamAV worker or
  service is the leading option); this ADR's deferred choice is Phase 2 only
  and does not waive the launch requirement in
  [security-privacy.md](../security-privacy.md).

## Consequences

- Attachments work in Phase 2 without adding a scanner to the test namespace,
  with a documented residual risk and compensating controls.
- A follow-up ADR will record the scanner implementation before production.
- Deletion is immediate at the object level; no version-suspension nuance.
- Bucket provisioning and credentials are manual/SealedSecret steps recorded
  in fleet docs when implemented.

## Verification

- Tests cover allowlist rejection, size/quota enforcement, presigned scope,
  tenant prefixes, no-versioning deletion and sandboxed serving headers for
  active types.
- Launch checklist requires scanning enabled before production.
