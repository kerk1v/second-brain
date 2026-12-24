# 0064 — Attachment malware scanning in a separate ClamAV container

- Status: Accepted; implemented
- Date: 2026-12-24
- Deciders: repository owner (kerk1v)

## Context

ADR [0016](0016-attachments-silo-limits-scanning.md) deferred virus scanning
during Phase 2 and required it before production. Uploads were marked
`ready` without inspection, relying on compensating controls. The owner
asked to implement scanning now in a **separate container**, with **no
quarantine**: infected files are deleted immediately and the uploader is
informed. Only files that can potentially contain malicious content should
be scanned.

## Decision

- **Separate scanner container.** `secondbrain-clamav` runs the official
  unprivileged ClamAV image (`clamav/clamav:1.5.5-debian-unprivileged`,
  digest pinned) as its own Deployment/Service listening on TCP `3310` with
  a 2 GiB signature-database PVC and a ConfigMap for `clamd.conf` /
  `freshclam.conf`. It also runs as a Compose service. The API talks to it
  over clamd's `zINSTREAM` protocol from a small client
  (`services/api/app/attachments/scanner.py`) with a timeout and one retry;
  antivirus code never runs inside the API process.
- **Production requires the scanner.** `CLAMAV_HOST`/`CLAMAV_PORT` configure
  the client; `APP_ENV=production` rejects startup without `CLAMAV_HOST`.
  In development/tests without a configured scanner, scanning is skipped
  with a warning; tests inject a fake scanner.
- **Selective scanning.** Everything on the attachment allowlist except
  plain-text formats (`text/plain`, `text/markdown`, `text/csv`,
  `application/json`; source code is stored as `text/plain`) is scanned:
  PDF, RTF, EPUB, OOXML (DOCX/XLSX/PPTX), OpenDocument, iWork, XML, HTML,
  SVG, raster images, audio and video. Text-only uploads skip the scanner.
- **Upload flow (no quarantine).** The original is written to storage, the
  row moves to `scanning`, and the API scans the bytes before marking the
  attachment `ready` and generating thumbnails:
  - clean → normal ready flow (preview, `attachment.ready` outbox event);
  - infected → delete the stored object immediately, delete the attachment
    row, write an audited `attachment.malware_detected` event (filename,
    content type, size, signature), log a warning and return `422
    malware-detected` ("This file contains malware and was deleted."). No
    quarantine state, object or copy is retained;
  - scanner unavailable/error → fail closed: delete the stored object and
    attachment row and return `503 scanning-unavailable` ("Virus scanning
    is unavailable. The file was not saved; try again later.").
- **Import scanning.** ZIP import (`POST /v1/import/zip`) scans every
  scannable attachment in the archive before storing anything; an infected
  file rejects the whole import with `422 malware-detected` (audited) and
  no partial data is written. Text-only files are skipped. Scanner errors
  reject with `503`.
- **User feedback.** The Attachments panel and the editor upload error
  state map `malware-detected` and `scanning-unavailable` to translated
  messages in all ten languages, so the uploading user is informed directly
  in the UI. Download/preview/content endpoints already only serve `ready`
  attachments; a `scanning` row is never downloadable.
- **ClamAV limits.** The scanner container is configured with
  `StreamMaxLength 128M`, `MaxFileSize 128M`, `MaxScanSize 512M`,
  `MaxThreads 8`, `MaxQueue 100` and `ConcurrentDatabaseReload no` to cover
  the 100 MB attachment cap with bounded memory.

## Consequences

- Uploads and imports of potentially active/binary/document files now block
  on the scanner for the duration of the scan; text-only uploads do not.
  The scanner container needs roughly 1–4 GiB RAM to hold ClamAV
  signatures (4 GiB limit in the test bundle); it refreshes signatures daily
  through FreshClam on the PVC.
- Scanner downtime blocks scannable uploads and imports rather than
  admitting unscanned files (fail closed). The uploader can retry later.
- Infected files are deleted immediately rather than quarantined; the only
  retained record is the audit event metadata. No `quarantined` status is
  used.
- The existing `scanning` status is transient during the upload request;
  `quarantined` remains reserved in the schema but unused.
- Existing attachments uploaded before this change are not retroactively
  scanned; they keep their current `ready` status.

## Verification

- Backend tests (`tests/test_attachment_scanning.py`): scannable-type
  selection; clamd `INSTREAM` protocol/result parsing against a fake TCP
  server including retry; clean upload scanned and ready; text uploads
  skipped; infected upload deleted from storage and DB, audited and rejected
  with `422`; scanner failure deletes and returns `503`; infected ZIP import
  is rejected with no new workspace; production settings require
  `CLAMAV_HOST`.
- Existing attachment and export/import suites pass.
- Web tests: upload client maps `malware-detected`/`scanning-unavailable`;
  Attachments panel and editor show the translated malware-deleted message;
  i18n parity covers all ten languages.
- Live verification on `secondbrain-test`: ClamAV pod ready/PONG, real
  upload of an EICAR test file deleted and rejected, clean PDF accepted,
  text upload skipped.
