# Security and privacy

**Status:** Phases 1–5 are implemented and deployed to the test cluster. The
account layer is implemented with built-in password accounts and SMTP e-mail
(registration, verification, password recovery, member management, operator
console, audit log, plan limits) per ADR
[0039](decisions/0039-account-layer-local-auth-implementation.md); Stripe
billing is integrated and active in test mode (ADR 0041), and legal pages,
cookie consent and break-glass access are implemented (ADR 0042). Stripe live
mode is still pending. Identity is local to the application (ADR 0051). Design
in [account-and-billing.md](account-and-billing.md).

## Authentication

- **Built-in local accounts (ADRs 0039, 0051):** the API owns email/password
  registration, login, e-mail verification, password recovery and in-app
  password change (scrypt hashes, 10-character minimum, lockout after 5 failed
  attempts; ADR [0061](decisions/0061-user-password-change.md)). There is no
  external identity provider.
- Sessions are API-issued, audience-scoped short-lived JWTs stored in an
  httpOnly `sb_session` cookie by the Next.js BFF and forwarded as bearer
  tokens; signature, issuer, audience and expiry are verified by the API.
- Verification and reset tokens are random, stored hashed, single-use and
  time-limited (24 h / 1 h); e-mails go through the owner's SMTP server.
- Membership is re-resolved from Postgres on every request; token claims
  alone never authorize access.
- Session revocation and membership changes take effect on the next API
  request; changing or resetting a password invalidates all earlier session
  tokens through a password-version claim, and membership changes take effect
  on the next API request. Realtime tokens are short-lived and scoped to one
  room.
- `AUTH_MODE=dev` (open e-mail sign-in) remains available for tests only and
  is rejected when `APP_ENV=production`.
- **Post-MVP (not implemented):** Google and Apple sign-in as in-app OIDC
  methods for local accounts is documented in
  [post-launch-improvements.md](post-launch-improvements.md#2-google-and-apple-sign-in-for-local-accounts)
  and ADR [0052](decisions/0052-google-apple-sign-in.md). When implemented,
  both providers become authentication subprocessors and the privacy policy
  and subprocessor list must be updated in all locales.

## Authorization

- Deny by default. Every endpoint and job handler checks a permission for the
  authenticated user's membership in the active tenant.
- Role matrix and tenant rules are in [multi-tenancy.md](multi-tenancy.md).
- Internal service calls use a dedicated service identity with least
  privilege and still enter tenant context.
- Client-supplied tenant identifiers, document IDs for AI context, storage
  keys and search filters are never trusted as authorization.

## Tenant isolation

Isolation is enforced in the database (forced RLS, composite constraints), in
applications (repositories, authorization), and at every external boundary
(S3 prefixes, search engine filters, realtime rooms, jobs, AI retrieval,
caches, telemetry). The full design and required tests are in
[multi-tenancy.md](multi-tenancy.md). Any cross-tenant data exposure is a
shipping-blocking defect and a security incident.

## Data classification

| Class | Examples | Handling |
| --- | --- | --- |
| Workspace content | Note titles, BlockNote JSON, plaintext, chunks, attachment bytes, extracted text | Encrypted in transit and at rest; accessible only to workspace members per role; included in export/delete; never logged or sent to analytics. |
| Account data | User ID, email (unique per account, case-insensitive), display name, password hash, memberships, plan and Stripe customer/subscription ids (`user_billing`) | Stored in Postgres; access restricted; exported/deleted with account rules; never logged. |
| Operational metadata | IDs, timestamps, sizes, sync state, usage counts | Internal; access controlled; can appear in telemetry without content. |
| Security/audit | Audit events, IP hashes | Append-only; restricted access; retained with the workspace (ADR 0004); removed on tenant deletion unless legal hold applies. |
| Secrets | BYO user/tenant AI provider credentials, DB URLs, signing keys | Secret store or application-encrypted at rest; never committed, logged, exported or sent to browsers. |

## Encryption and cryptography

- TLS for all network traffic, including internal service calls where the
  platform supports it.
- Encryption at rest via PostgreSQL storage and Silo/S3 capabilities; verify
  and document actual guarantees before launch.
- **Decided (ADR [0002](decisions/0002-no-end-to-end-encryption.md)):** no
  end-to-end encryption. Server-side full-text search, embeddings, previews
  and AI require the service to read content; TLS in transit and encryption
  at rest still apply. This trade-off must be stated plainly in user-facing
  privacy documentation. A future client-only encrypted notebook would be a
  separate feature with no search or AI.
- Hashing (for example deduplication or IP hashing) uses standard
  cryptographic hash functions; no custom cryptography.

## Secrets management

- Secrets live in the runtime secret store and are injected as environment
  variables at deploy time.
- `.env.example` contains placeholders only. `.gitignore` excludes `.env*`
  except the example.
- Rotate database, S3, realtime, job-system and infrastructure credentials on
  a documented schedule and immediately on suspected compromise.
- **AI is bring-your-own (ADR [0005](decisions/0005-byo-ai-usage-ledger.md)):**
  the project has no AI provider keys, embedded models or fallback
  credentials in any environment. Provider credentials belong to users or
  tenants.
- User/tenant AI provider credentials are envelope-encrypted server-side
  (KMS or secret-manager key) before storage, only decryptable by the AI
  execution path, write-only through the API (masked hint only after
  creation), and excluded from exports, logs and telemetry. Users can rotate
  or delete their credentials; owners/admins can rotate/delete tenant
  credentials. Verification uses a minimal provider call.
- The web browser receives no long-lived service or provider credentials;
  only the httpOnly local session cookie, scoped realtime tokens and permitted
  AI model/reasoning choices; attachments are uploaded and downloaded through
  the API proxies, never by direct browser access to object storage (ADR
  [0058](decisions/0058-attachments-via-api-only.md)).

## Application security

- **Input validation:** Pydantic models and size limits on every endpoint;
  document JSON validated against the versioned BlockNote schema before save.
- **SQL:** parameterized queries only; dynamic query fragments come from
  allowlists; FTS query building is injection-safe.
- **XSS:** note content rendered through the editor schema; raw HTML blocks
  are sanitized on render and save; markdown links restricted to safe
  schemes; user-uploaded SVG/HTML served from a sandboxed origin or with
  strict sandbox headers.
- **CSRF/CORS:** httpOnly, SameSite=Lax session cookies; the API accepts
  bearer tokens only from the BFF; CORS is limited to the app origin.
- **Headers:** HSTS, frame-ancestors, nosniff, referrer policy and a tuned CSP
  including websocket origins for realtime.
- **SSRF:** link previews and URL fetching are not enabled in v1; if added,
  they require an allowlist, private-IP blocking and timeouts.
- **Rate limiting:** per user and per tenant for writes, search, uploads and
  AI; quotas on storage and tokens; optional AI soft/hard budgets in
  estimated cost with clear over-budget errors.
- **Dependencies:** lockfiles committed; automated vulnerability scanning;
  review before upgrading major versions.
- **Errors:** stable problem-details responses; no SQL, stack traces, provider
  responses or other-tenant identifiers.
- **Prompt injection:** retrieved notes are treated as untrusted data, not
  instructions; tools are restricted and read-only unless the user confirms a
  write; answers cite sources.
- **Abuse:** strict MIME allowlist and content inspection, size/rate limits,
  sandboxed delivery for active types, AI quota enforcement, audit of
  anomalous admin actions. Potentially malicious attachments are scanned by
  a separate ClamAV container on upload/import; infected files are deleted
  immediately (no quarantine) and scanner outages fail closed (ADR
  [0064](decisions/0064-attachment-virus-scanning.md)).

## Threat model summary

| Threat | Primary mitigations |
| --- | --- |
| Cross-tenant read/write | Forced RLS, composite FKs, membership checks, tenant-scoped tokens for realtime/jobs/AI, isolation test suite |
| Stolen session or token | Short-lived credentials, HTTPS, httpOnly same-site cookies, token TTL, revocation |
| Malicious attachment | Strict MIME allowlist, content inspection, sandboxed delivery and CSP for active types, size/rate limits; separate ClamAV scan before ready, immediate deletion of infected files with uploader feedback, fail-closed on scanner failure (ADR [0064](decisions/0064-attachment-virus-scanning.md)) |
| XSS via note content or SVG | Schema validation, sanitization, sandboxed serving, CSP |
| Prompt injection via notes | Untrusted-data framing, limited/read-only tools, confirmation for writes, citations |
| Stolen or misused BYO AI provider credential | Envelope encryption at rest, write-only API, least-privilege server-side decrypt, role checks, masked hints, rotation/deletion, no logging or export, isolation tests |
| User-chosen AI provider retaining data | BYO choice and transparency; UI states which provider receives content; minimum data sent; no automatic AI calls; provider terms are between credential owner and provider |
| Exhausted AI/storage budget | Per-tenant/per-user rate limits and optional hard cost budgets; clear errors; alerts |
| Compromised subprocessor | Least-privilege keys, scoped data sent, incident process, provider review |
| Support/operator access | Audited, time-bounded, no routine content access; break-glass procedure documented before launch |
| Backup or export leak | Encrypted storage, restricted access, export link expiry and deletion |
| Incomplete tenant deletion | Purge workflow covers Postgres, S3, search, vectors, realtime, jobs, caches; verification step and audit |

## Privacy and compliance

- **Data export:** a workspace owner/admin can request a workspace bundle
  containing documents (JSON and Markdown), metadata, attachment manifest and
  files. Members may export content they created (documents they authored and
  attachments they uploaded) plus their own account/usage data (ADR
  [0018](decisions/0018-viewer-member-permissions.md)); viewers cannot export.
  Delivery is via a short-lived link; the bundle expires and is deleted.
  Exports exclude provider credentials and other tenants' data.
- **Deletion:** user deletes are soft deletes (member+ only; viewers cannot
  delete, list Trash, restore or purge) visible in a tenant-scoped Trash with
  restore and confirmed permanent delete, which removes data and stored
  attachments; an automatic grace-window purge is still to be added. Workspace
  deletion triggers a purge across all stores, audited on completion.
- **Subprocessors:** Silo/S3 hosting, SMTP mail server, Stripe billing,
  realtime provider, job platform, observability backend. Embeddings and reranking for search run
  **locally on the deployment's CPU** (`intfloat/multilingual-e5-small` and
  `ms-marco-MiniLM-L-6-v2`, ADRs [0029](decisions/0029-local-embeddings-e5-small.md),
  [0030](decisions/0030-local-reranker-ms-marco-minilm.md)); note chunks,
  queries and candidates are not sent to any third party for embedding or
  reranking. External AI providers are **not bundled** by the project: when a
  user or tenant configures one (for example OpenAI, Anthropic, DeepSeek) for
  an explicitly triggered chat/reasoning feature, the requested content is
  sent to that provider under the credential owner's account and terms. The UI
  discloses the selected provider before use; legal review confirms how
  user-selected providers are described in the privacy
  policy/subprocessor list.
- **AI provider terms:** the credential owner chooses the provider and is
  responsible for its terms; UI and docs link to provider data-handling
  information. The platform sends only the minimum content needed for the
  requested feature and never makes unsolicited AI calls. Workspaces can
  disable AI entirely, and users can decline personal configuration.
- **Analytics:** minimal, aggregate, no note content; opt-in where required.
- **Residency:** data location depends on hosting, SMTP, Stripe, realtime and
  jobs;
  embeddings and reranking stay on the deployment (local models, ADRs
  0029/0030); AI chat content additionally goes to the user/tenant-selected
  provider and its region. Document before launch.
- **Retention:** **Decided (ADR
  [0004](decisions/0004-unlimited-data-retention.md)):** workspace content
  (documents, versions, attachments, chunks, audit events) is retained
  indefinitely while the workspace exists; there is no automatic age- or
  count-based pruning. Data volume follows the subscription tier (ADR
  [0003](decisions/0003-saas-subscription-tiers.md)). User-initiated deletion
  and export rights still apply.
- **User rights:** support access, correction, export and deletion requests
  through documented operator procedures.

## Accounts, operator access and billing

- **Identity:** the API owns sign-up, sign-in, password recovery, e-mail
  verification and sessions with built-in local accounts; verification and
  reset e-mails go through the owner's SMTP server. No external identity
  processor receives account data.
- **Members:** owner/admin invite, change roles and remove members through
  the app's Members page; invitations use single-use e-mailed tokens; the
  last owner cannot be removed or demoted.
- **Global operator:** a separate, app-owned operator capability (not a
  tenant role) gives a small set of accounts an `/admin` console for tenant
  and user metadata, usage/quotas, plan overrides and feature flags. Operators
  do not read note content routinely; any content access requires an
  explicit, time-limited, audited break-glass action targeted at a user,
  covering documents authored by that user or in workspaces they own (ADR
  [0054](decisions/0054-admin-workspaces-page-and-user-break-glass.md)). All
  operator actions are written to `audit_events`.
- **Billing:** Stripe Billing (Checkout, Customer Portal, signed idempotent
  webhooks) with Free/Pro/Team plans and a 14-day Pro trial; quotas are
  enforced server-side and downgrades never delete data. Stripe secrets are
  deployment secrets.

## Audit logging

Security-relevant events are written to the append-only `audit_events` table
with actor, tenant, action, target and timestamp (the table is planned in ADR
0038 and not created yet): role/membership changes,
invitations, workspace export, workspace deletion, suspension, admin
attachment download, attachment malware detection, AI policy/feature toggles, AI
provider credential add/rotate/delete, budget changes and operator actions.
Audit logs exclude note content, file bytes and credential values.

## Incident response

- A security contact and private vulnerability-reporting channel are published
  before any public launch.
- Suspected cross-tenant exposure is handled as a high-severity incident:
  contain, assess affected tenants, notify per legal requirements, and add a
  regression test.
- Break-glass operator access is logged and reviewed.
- Attachment malware detections are recorded in the audit log
  (`attachment.malware_detected`) and logged without file contents; infected
  objects are deleted immediately.

## Open decisions

- Data residency and hosting regions.
- Subprocessor list (BYO AI providers are user/tenant-selected, not bundled).
- Security contact, disclosure policy and launch compliance scope.
- Credential-encryption key management and rotation details.
- Presigned URL residual-risk hardening (delete object on failed confirm,
  shorter download TTL, scrub query strings from storage/proxy logs) is
  deferred to Phase 6 (ADR
  [0022](decisions/0022-s3-hardening-deferred-phase6.md)).
