# 0026 — BYO credential scopes, workspace semantic opt-in and AES-256-GCM encryption

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Provider credentials are a high-sensitivity secret class. ADR
[0005](0005-byo-ai-usage-ledger.md) allows tenant and personal credentials;
Phase 4 introduces provider configuration and workspace-wide embeddings. The
owner first selected personal credentials only, then clarified that tenant
credentials should be supported for the shared workspace index. This ADR
settles the resulting scopes, who may enable semantic indexing, and how
credentials are stored.

## Options considered

1. **Credential scopes** — tenant and personal credentials; tenant-only;
   personal-only with private per-user indexes.
2. **Who enables workspace semantic indexing** — owner/admin enables
   workspace-wide; any member enables; per-user private index.
3. **Encryption at rest** — application-level AES-256-GCM with a sealed
   environment key and key-id rotation; Fernet/MultiFernet; external KMS.

## Decision

- **Both credential scopes are supported in Phase 4.**
  - **Tenant credentials** are configured by workspace owners/admins, are
    usable by members under workspace policy, and are the only credentials
    used for workspace-wide background work (semantic indexing and
    re-embedding).
  - **Personal credentials** are configured by each user, usable only by that
    user, and hidden from tenant admins. They are used only for
    user-initiated calls (for example a user's search query embedding or
    rerank) when compatible with the workspace index; a workspace index is
    embedded with a single tenant-selected model, so query embeddings must
    match that provider/model and dimension. Personal credential usage is
    private to that user.
  - Workspace policy may disallow personal credentials. Viewers remain
    read-only and cannot use AI (ADR [0018](0018-viewer-member-permissions.md)).
    AI stays off until a provider credential is configured and a named
    feature is enabled; there is no implicit provider/credential fallback.
- **Workspace semantic indexing is opt-in and enabled by the owner/admin.**
  Only owners/admins can enable semantic search for a workspace, configure
  the tenant embedding provider/model and trigger the initial backfill (with
  an estimated usage notice). Members then benefit from semantic/hybrid
  search without needing their own embedding key.
- **Credential encryption: AES-256-GCM at the application layer with a key
  identifier for rotation.** Credentials are encrypted server-side before
  storage with a 256-bit key from `AI_CREDENTIAL_ENCRYPTION_KEY` (delivered
  via the sealed secret store, not committed). The ciphertext envelope
  records a key id (for example `v1:<key-id>:<nonce>:<ciphertext>`) so a new
  key can be deployed and records rotated while old keys remain readable;
  only the server-side AI execution path decrypts credentials. APIs are
  write-only, return only a non-secret hint, and credentials never appear in
  logs, telemetry or exports. No external KMS is required for the test
  cluster; one can be added later without changing the envelope.

## Consequences

- `secondbrain-secrets` needs an `AI_CREDENTIAL_ENCRYPTION_KEY` when Phase 4
  deploys; rotating it requires re-encrypting stored credentials.
- Tests must prove tenant credentials authorize workspace indexing, personal
  credentials are invisible to other users and admins, and user-initiated
  queries cannot silently use a mismatched embedding model.
- Enabling semantic search creates chunk storage and provider usage; the
  backfill estimate and budget states are surfaced before confirmation.

## Verification

- Role/authorization tests for tenant vs personal credential CRUD,
  write-only API behavior, personal-key invisibility and policy checks.
- Encryption tests: round-trip, tamper detection (GCM), key-id rotation and
  plaintext-never-stored assertions.
- Tests prove background embedding uses only tenant credentials; personal
  credentials only handle their owner's initiated calls; viewers are denied.
- Semantic opt-in tests: indexing/backfill cannot run without owner/admin
  enablement, configured tenant credential and explicit confirmation.
