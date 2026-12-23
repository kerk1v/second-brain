# Multi-tenancy

**Status:** tenant model, role checks and forced RLS are implemented across
`services/api/app/auth`, `app/tenancy.py`, all migrations through `0014` and
the isolation test suites; subsystem details above are implemented.

Second Brain is multi-user and multi-tenant from the first schema. A tenant is
a workspace. A user may belong to several workspaces (for example a personal
workspace plus a shared one) and switches between them in the UI.

## Tenant model

- Each workspace has a stable `tenant_id` (UUID) and a human-readable slug.
- A personal workspace is created for each new user.
- Any authenticated user can create additional workspaces (`POST /v1/workspaces`); the creator becomes owner. The primary owner can rename (`PATCH /v1/workspaces/{id}`) and delete (`DELETE /v1/workspaces/{id}`, never the only workspace) a workspace (ADR [0055](decisions/0055-workspace-create-rename-delete.md)).
- Workspaces and users are app-owned in Postgres; the built-in local account
  system is the only identity path. There is no external identity provider.
- Users register with email and password; sessions are API-issued JWTs held
  in an httpOnly cookie. The API resolves membership from Postgres on every
  request; token claims alone are never sufficient authorization.
- Users can be in multiple tenants. The active tenant is part of the session
  and is re-validated server-side on every request.

## Roles and permissions

| Capability | Owner | Admin | Member | Viewer |
| --- | --- | --- | --- | --- |
| Read documents and attachments | yes | yes | yes | yes |
| Create/edit documents, upload attachments | yes | yes | yes | no |
| Use AI features and reminders | yes (allowed credentials) | yes (allowed credentials) | yes (allowed credentials) | no (read-only; no AI, no reminders) |
| Configure tenant AI provider credentials, policy and budgets | yes | yes | no | no |
| Manage tags, spaces, links | yes | yes | yes | no |
| Invite/remove members, change roles | yes | yes (except owners) | no | no |
| Workspace settings, billing/quota overrides | yes | limited | no | no |
| Export workspace data | yes | yes | own content only (documents they authored, attachments they uploaded, own account/usage data) | no |
| Delete workspace | yes | no | no | no |

Rules:

- At least one owner must remain; removing/demoting the last owner fails.
- Permission checks happen in the Python API service layer per action, not
  only in the UI.
- Authorization is deny-by-default; unknown roles or statuses are rejected.

## Defense in depth

Tenant isolation is enforced at every layer; no single layer is trusted alone.

1. **Session and token.** The local login route establishes an httpOnly
   session cookie; the API accepts an audience-scoped short-lived JWT.
2. **API authorization.** Membership and role are resolved from Postgres; the
   tenant comes from the authenticated context, not from client input.
3. **Database RLS.** Forced row-level security on every tenant-owned table,
   keyed on transaction-local `app.tenant_id`. Runtime roles cannot bypass it.
4. **Query construction.** Repositories require tenant context and include
   `tenant_id` predicates; composite foreign keys prevent cross-tenant
   references.
5. **Storage.** S3 keys are prefixed `tenant/<tenant_id>/...`; uploads and
   downloads go through the API proxies only after authorization, and no
   presigned URLs are issued (ADR 0058).
6. **Search and vectors.** Postgres FTS and pgvector queries run under RLS.
   External search projection carries `tenant_id`, is filtered per query and
   uses per-tenant or least-privilege credentials; index rebuilds are
   tenant-scoped.
7. **Realtime.** Room names include the tenant and document ID; tokens are
   minted by the API only after checking membership and document access; the
   provider cannot be asked to join a room from another tenant.
8. **Jobs and workers.** Job payloads carry the tenant, are authenticated,
   and every handler enters tenant context before touching the database.
9. **AI and retrieval.** Context is assembled from tenant-scoped queries only;
   the browser cannot pass arbitrary document IDs to widen retrieval. Provider
   credentials are bring-your-own, encrypted server-side and write-only:
   tenant configurations are manageable by owner/admin and usable per policy;
   personal configurations are visible and usable only by their owner, even
   to tenant admins. Every AI call resolves a configuration allowed for the
   requesting user/tenant, never one from another tenant or user, and records
   an `ai_usage` row under tenant context. Workspace-wide background AI jobs
   use only tenant-scoped credentials and explicit opt-in.
10. **Observability and caches.** Any cache key includes the tenant. Telemetry
    may carry `tenant_id` as an attribute but never document content or
    prompts.

## Row-level security pattern

- Runtime database roles have `NOBYPASSRLS` and are not table owners.
- Every tenant-owned table runs `ENABLE ROW LEVEL SECURITY` and
  `FORCE ROW LEVEL SECURITY`.
- On entering a request or job transaction, the application executes
  `SET LOCAL app.tenant_id = '<uuid>'`. The setting is transaction-scoped so
  pooled connections cannot leak context between requests, provided the
  setting and query run in the same transaction.
- Policies use `current_setting('app.tenant_id', true)::uuid`. With a missing
  or empty setting, queries must return zero rows or fail, never fall back to
  all tenants. Verify this behavior in tests, including with a connection
  pooler.
- Migrations run as a separate owner role in a controlled context.
- A small allowlist of global tables (`users`, `tenants` lookup) is documented;
  access to them from runtime still goes through narrow queries.

## Tenant-scoped patterns per subsystem

### Attachments

- Object key: `tenant/<tenant_id>/attachments/<attachment_id>/<safe_filename>`
  plus derived `previews/...` under the same tenant prefix.
- Uploads are sent to the API (`POST /v1/workspaces/{tenant}/attachments`) and
  stored server-side; downloads, inline content and previews are API proxies.
  No presigned bucket URLs are used.
- Bucket is private; no tenant-agnostic public URLs.
- Antivirus scanning and preview jobs are tenant-scoped and update only that
  tenant's attachment row.

### Search engine projection (optional)

- Each indexed document includes `tenant_id` and `document_id`.
- Queries always filter on `tenant_id`; the API never trusts a client filter.
- Prefer a separate index per environment with tenant filtering, or separate
  per-tenant index where operational simplicity allows; decide with
  Meilisearch projection decision (ADR 0024).
- A deletion or workspace purge removes projection entries by tenant and
  confirms completion before reporting deletion done.
- No API keys with broad tenant access are exposed to browsers.

### Vectors

- Chunks hold `tenant_id`; RLS applies to chunk queries.
- ANN candidate retrieval must be constrained to the tenant before or during
  the index search. If the pinned pgvector version requires over-fetching with
  post-filtering, over-fetch enough and verify recall does not leak across
  tenants; never return neighbors from other tenants.
- Re-embedding jobs iterate per tenant and record model/dimension.

### Realtime

- Document room identifier: `tenant:<tenant_id>:doc:<document_id>` (or the
  provider's equivalent namespaced room).
- Token issuance endpoint checks document access in Postgres before minting a
  room token with the minimum role (read vs write).
- Snapshot callbacks from the realtime provider are authenticated and must
  include the tenant/document identity; the API rejects mismatches.
- Presence data stays inside the room and expires with the session.

### Background jobs and AI

- Every outbox event and job payload includes `tenant_id`.
- Job idempotency keys include the tenant.
- Rate limits and AI usage budgets are per tenant and per user.
- Tenant-wide background AI work (opt-in local embeddings) needs no external
  provider credential (local multilingual-e5-small, ADR 0029) and runs after
  explicit workspace opt-in; reranking is local too (ADR 0030). External chat
  calls use only a tenant provider configuration for workspace-wide work,
  while personal credentials are used only for actions initiated by their
  owner.
- Exports and deletions are audited with the actor and tenant; exports omit
  provider credentials and include the AI usage ledger.

## Tenant lifecycle

- **Provision:** registering a user creates a personal workspace and an owner
  membership immediately; any signed-in user can also create workspaces from
  the workspace switcher (ADR [0055](decisions/0055-workspace-create-rename-delete.md)).
  Members, invitations and roles are managed in the app (ADR [0039](decisions/0039-account-layer-local-auth-implementation.md)).
- **Rename/settings:** primary owner only; audited.
- **Suspend:** blocks API writes and realtime token issuance; reads may be
  restricted depending on the reason. Operator action, audited.
- **Export:** asynchronous job produces a bundle (JSON/Markdown documents,
  metadata, attachment manifest + files, AI usage ledger) in a temporary S3
  location with expiry. Provider credentials are excluded.
- **Delete:** primary owner-initiated from Settings with explicit
  confirmation; immediate hard delete of the workspace's tenant-owned rows
  and best-effort S3 object removal, audited (ADR
  [0055](decisions/0055-workspace-create-rename-delete.md)). The last
  remaining workspace cannot be deleted.

## Testing requirements

Isolation is proven by automated tests, not documentation:

- Seed two tenants A and B and assert every API route and repository refuses
  B's identifiers when authenticated as A.
- For every tenant-owned table, a test asserts RLS returns zero rows without
  tenant context and only the matching tenant's rows with it.
- Tests cover missing/forged tenant header, stale token after membership
  removal, cross-tenant foreign key attempts, attachment proxy scope, search
  results, vector neighbors, realtime token issuance, job handlers, AI
  provider configurations and AI usage ledger access (personal credential
  rows are inaccessible to tenant admins and other users).
- A schema test introspects tables to ensure any table with `tenant_id` has
  RLS enabled and forced, and that new tenant-owned tables cannot ship
  without a policy.
