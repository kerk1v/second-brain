# 0022 — Presigned-URL hardening deferred to Phase 6

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Phase 2 attachments use presigned S3 URLs from Silo (10-minute TTL). A review
identified hardening items: deleting objects when confirm fails (size or
content-type mismatch), shorter download TTL (60–300 s), scrubbing query
strings from Silo/Traefik logs, and documenting residual risk. The owner chose
not to include this in Phase 3.

## Options considered

1. Include hardening in Phase 3.
2. Defer the hardening to Phase 6 (hardening and operations before launch).

## Decision

**Defer the presigned-URL hardening to Phase 6.** Phase 3 stays focused on
realtime collaboration and offline editing.

Tracked for Phase 6:

- Delete the uploaded object (and preview) when confirm fails due to size or
  content-type mismatch, so mismatched uploads do not linger in storage.
- Reduce download presign TTL (proposed 60–300 s; upload TTL may stay near
  600 s).
- Scrub query strings from Silo/Traefik access logs and confirm no presigned
  URLs enter API/BFF logs.
- Document these as residual risks in
  [security-privacy.md](../security-privacy.md) and consider an
  API-proxied download option for high-sensitivity workspaces.

Phase 3 does not change the attachment implementation. Until Phase 6, the
existing controls remain: private bucket, tenant-prefixed keys, per-request
authorization before signing, short-lived scoped URLs, MIME allowlist,
content-type checks and `Content-Disposition` rules.

## Consequences

- No change to Phase 2 attachments in Phase 3; the residual risks remain
  documented and explicitly open for Phase 6.
- Production launch must not ship without the Phase 6 hardening items
  completed.

## Verification

- Phase 6 checklist includes the items above and tests for object deletion on
  failed confirm, TTL configuration and log redaction.
