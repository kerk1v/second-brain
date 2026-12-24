# Deployment

**Status:** Phases 1–6 and post-launch features are implemented and run on the
k3s test cluster (`secondbrain-test`, https://sb-test.kerkhoff.es).
Production infrastructure (staging/production namespaces, secret manager
automation, backups/PITR) remains proposed design.

## Environments

| Environment | Purpose | Notes |
| --- | --- | --- |
| Local | Development and tests | Docker Compose: PostgreSQL + pgvector, local S3-compatible endpoint or Silo dev bucket, optional search engine, optional realtime, web, API, worker. |
| Staging | Pre-production verification | Same topology as production, separate credentials and data. |
| Production | Real tenants | Managed/secrets-backed config, backups, monitoring. |

No production data is copied to local or staging environments.

## Implemented test deployment

| Item | Value |
| --- | --- |
| Cluster | `spainip-k3s` |
| Namespace | `secondbrain-test` (declared in the app bundle with keep annotation) |
| Fleet workspace | `kerk1v`; GitRepo `secondbrain-test` registered in `spainip/infra` |
| Public URL | https://sb-test.kerkhoff.es (Traefik IngressRoute, `certResolver: acmeresolver`) |
| Workloads | `secondbrain-postgres` (pgvector/pgvector:pg16), `secondbrain-api`, `secondbrain-worker` (Temporal worker + outbox relay), `secondbrain-web`, `secondbrain-realtime` (Hocuspocus/Yjs server), `secondbrain-clamav` (ClamAV 1.5.5 attachment scanner, ADR 0064), `secondbrain-meilisearch` (Meilisearch v1.60.2 derived search projection), `secondbrain-temporal` (auto-setup 1.29.7), `secondbrain-temporal-ui` (2.61.0, internal only) |
| Images | `ghcr.io/kerk1v/second-brain-api`, `ghcr.io/kerk1v/second-brain-web` and `ghcr.io/kerk1v/second-brain-realtime`, digest pinned |
| Storage | 5Gi `retained-local-path` PVC `secondbrain-postgres-data`; 2Gi `secondbrain-meilisearch-data`; 2Gi `secondbrain-models-data` (local model cache); 2Gi `secondbrain-clamav-data` (ClamAV signature database) |
| Secrets | `SealedSecret/secondbrain-secrets` (DB passwords, URLs, dev session secret, Silo `S3_ACCESS_KEY_ID`/`S3_SECRET_ACCESS_KEY`, `REALTIME_SECRET`, `AI_CREDENTIAL_ENCRYPTION_KEY`, `MEILISEARCH_MASTER_KEY`); `secondbrain-assistant` holds `ASSISTANT_SERVICE_TOKEN` for the Phase 5 broker |
| Object storage | Silo bucket `secondbrain-test` (private, no versioning), policy `secondbrain-test-only`, user `secondbrain-test` |
| Auth | `AUTH_MODE=dev` for the test namespace (open email sign-in, seeded demo workspaces) |
| Migrations | API init container runs `alembic upgrade head` as the `postgres` owner; API uses `secondbrain_app` (`NOBYPASSRLS`) |

Local development: `infra/compose/docker-compose.yml` runs PostgreSQL 16 +
pgvector, the API, the realtime server, the web app and Temporal. CI
(`.github/workflows/ci.yml`) runs backend lint/tests against a pgvector
service container, web lint/typecheck/tests/build, realtime
typecheck/tests/bundle, and Fleet bundle validation.
`.github/workflows/images.yml` builds and pushes images on changes under
`services/api/**`, `services/realtime/**` or `apps/web/**`.

Operational details, secret rotation and backup commands are in
[fleet/secondbrain-test/README.md](../fleet/secondbrain-test/README.md).

Accounts are app-owned and local (`AUTH_MODE=local`): email/password
registration, verification and password recovery are implemented in the API
with sessions delivered as httpOnly cookies through the BFF. Production must
not use dev auth (`APP_ENV=production` rejects it).

Attachment malware scanning runs in the separate `secondbrain-clamav`
container (Service `secondbrain-clamav:3310`, ADR
[0064](decisions/0064-attachment-virus-scanning.md)). The API and worker
receive `CLAMAV_HOST=secondbrain-clamav` and `CLAMAV_PORT=3310`;
`APP_ENV=production` requires `CLAMAV_HOST`. ClamAV keeps its signature
database on the `secondbrain-clamav-data` PVC and refreshes it with
FreshClam.

## Phase 2 deployment (implemented in `secondbrain-test`)

- Self-hosted Temporal server (auto-setup 1.29.7, Postgres persistence,
  `BIND_ON_IP=0.0.0.0`, pod-IP broadcast address), internal-only Temporal UI
  and the Python worker/outbox relay run in `secondbrain-test` (ADR
  [0017](decisions/0017-temporal-self-hosted-phase2.md)).
- Silo bucket `secondbrain-test` (private, no versioning), policy
  `secondbrain-test-only` and user `secondbrain-test` are provisioned; the S3
  access/secret keys are in the `secondbrain-secrets` SealedSecret and the API
  and worker receive the in-cluster endpoint plus the public signing endpoint
  (ADR [0016](decisions/0016-attachments-silo-limits-scanning.md); runbook in
  [silo-setup.md](silo-setup.md)).
- Capacitor configuration ships alongside the PWA (ADR
  [0013](decisions/0013-phase2-scope-mobile-languages.md)); native projects are
  generated with `pnpm --filter web cap:add:android` / `cap:add:ios`.
- UI ships English and Spanish locales with a complete catalog parity test.

## Phase 3 deployment (implemented in `secondbrain-test`)

- `Deployment/secondbrain-realtime` runs `ghcr.io/kerk1v/second-brain-realtime`
  (Hocuspocus v4 + TipTap/ProseMirror schema and y-tiptap, non-root,
  read-only rootfs) on port
  1234 with `API_BASE_URL=http://secondbrain-api:8000`,
  `REALTIME_DEBOUNCE_MS=4000`, `REALTIME_MAX_DEBOUNCE_MS=10000` and
  `REALTIME_SECRET` from `secondbrain-secrets` (sealed into
  `sealedsecret.yaml`).
- `IngressRoute/secondbrain-test` routes `Host(sb-test.kerkhoff.es) &&
  PathPrefix(/realtime)` to `secondbrain-realtime:1234` before the web route,
  so browsers connect to `wss://sb-test.kerkhoff.es/realtime`. TLS uses the
  shared `acmeresolver`.
- The API receives `REALTIME_URL=wss://sb-test.kerkhoff.es/realtime`,
  `REALTIME_TTL_SECONDS=900` and the same `REALTIME_SECRET` for signing
  room tokens and verifying HMAC snapshot callbacks.
- Migration `0003_phase3` adds `realtime_snapshots` and
  `realtime_document_states` (forced RLS). The API init container applies it
  on rollout.
- No new PVC or external service is needed; room state is persisted in
  Postgres through the API.

## Phase 4 deployment (implemented in `secondbrain-test`)

- `Deployment/secondbrain-meilisearch` runs
  `getmeili/meilisearch:v1.60.2` (digest pinned, non-root, read-only rootfs)
  with `MEILI_ENV=production`, analytics disabled, a 2Gi retained-local-path
  data volume and the master key from `MEILISEARCH_MASTER_KEY`. The API
  derives and caches a search-only key at runtime; keys never reach the
  browser. The service is internal (`secondbrain-meilisearch:7700`), not in
  the IngressRoute.
- API and worker receive `AI_CREDENTIAL_KEY_ID=v1`,
  `AI_CREDENTIAL_ENCRYPTION_KEY` (sealed random 32-byte base64 AES-256-GCM
  key), `MEILISEARCH_URL=http://secondbrain-meilisearch:7700`,
  `MEILISEARCH_ENABLED=true` and `MEILISEARCH_API_KEY` from the sealed
  master key.
- Migration `0004_phase4` is applied by the API init container and adds the
  AI credential/settings/usage tables, `document_chunks` (pgvector, HNSW)
  and `search_sync_state`, all forced-RLS.
- The Temporal worker registers the new document-processing, semantic
  backfill/re-embed and search-reindex workflows and activities; the outbox
  relay maps `document.changed`, `document.deleted`, `semantic.backfill`,
  `semantic.reembed` and `search.reindex`.
- No project-owned AI keys exist: external-provider features stay disabled
  until a tenant credential (owner/admin) or personal credential is added and
  the named feature is enabled.
- **Local models (ADRs [0029](decisions/0029-local-embeddings-e5-small.md),
  [0030](decisions/0030-local-reranker-ms-marco-minilm.md)):**
  semantic search uses CPU-only `intfloat/multilingual-e5-small` (384 dims)
  and reranking uses `ms-marco-MiniLM-L-6-v2` via fastembed/ONNX Runtime in
  the API (query embedding/reranking) and worker (chunk embedding). Model
  weights are downloaded once into the `secondbrain-models-data` PVC mounted
  at `/models` (`LOCAL_MODEL_CACHE_DIR=/models/fastembed`, `HF_HOME=/models/huggingface`,
  `HF_HUB_DISABLE_XET=1`, ~220 MB after both models); no AI provider
  credential is needed. API and worker request 512Mi and have a 2Gi memory
  limit (loading both ONNX models exceeded the earlier 512Mi limit and was
  OOMKilled). Migration `0005_phase4_local_models` rebuilds `document_chunks`
  as `vector(384)` and schedules a backfill for enabled workspaces; migration
  `0006_phase4_local_defaults` sets local model DB defaults.
- Local Compose includes a `meilisearch` service, local-only AI key /
  Meilisearch env values and a `modeldata` volume for the local model cache.

## Production topology (proposed)

- **Web:** Next.js container, at least two replicas behind TLS.
- **API:** Python API container, at least two replicas, stateless.
- **Worker:** Python worker container(s) for jobs, content processing and
  scheduled work.
- **PostgreSQL:** 16+ with `pgvector` extension enabled, managed or
  self-hosted with verified backup/restore. Separate owner/migration and
  runtime roles; runtime roles subject to forced RLS.
- **S3:** new private bucket in the existing Silo deployment, with lifecycle
  rules.
- **Search engine (optional):** self-hosted Meilisearch in the private
  network (Phase 4, ADR [0024](decisions/0024-meilisearch-deployment-phase4.md)).
- **Realtime:** self-hosted Hocuspocus/Yjs container(s) behind TLS WebSocket
  routing (ADR [0020](decisions/0020-realtime-provider-self-hosted.md)).
- **Job system:** Temporal or Inngest per ADR, cloud or self-hosted.
- **Observability:** OpenTelemetry collector plus backend.
- **Local models:** CPU `intfloat/multilingual-e5-small` (embeddings) and
  `ms-marco-MiniLM-L-6-v2` (reranking), run by the API/worker (no GPU, no
  external provider, model weights on a persistent cache volume).
- **External:** External AI providers are not bundled or provisioned by the
  platform; when enabled for chat/reasoning (Phase 5),
  requests use user/tenant-configured providers (OpenAI, Anthropic, DeepSeek).
  Embeddings and reranking are local only. The deployment stores only the
  credential-encryption key and provider registry/price catalog config.

Placement details (existing Kubernetes/cluster, registry, ingress, DNS) must
be confirmed against the current Silo and cluster setup before phase 1
deployment work.

## Configuration

All configuration comes from environment variables validated at startup.
`.env.example` in implementation phases will contain placeholders only.

Indicative groups:

| Area | Variables (examples) |
| --- | --- |
| Core | `APP_ENV`, `APP_BASE_URL`, `API_BASE_URL` |
| Database | `DATABASE_URL`, `DATABASE_MIGRATION_URL` |
| Auth | `AUTH_MODE` (`local` in the test deployment, `dev` test-only), `LOCAL_ALLOW_SIGNUP`, `PASSWORD_MIN_LENGTH`, `LOGIN_MAX_FAILED_ATTEMPTS`, `LOGIN_LOCKOUT_SECONDS`, `DEV_SESSION_SECRET` |
| E-mail (SMTP) | `SMTP_HOST`, `SMTP_PORT`, `SMTP_STARTTLS`, `SMTP_SSL`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_FROM_NAME` — test deployment uses mailcow `mail.spainip.es:587` with mailbox `secondbrain@conxtor.com` (sealed in `secondbrain-accounts`) |
| Operator bootstrap | `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD` — creates/updates the verified operator account at startup and creates a personal workspace only when the operator has none (idempotent across restarts, guarded by an advisory lock and the RLS self-membership lookup); sealed in `secondbrain-accounts` in the test deployment |
| Billing (Stripe, ADR 0041) | `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` (optional `secondbrain-stripe` Secret in `secondbrain-test`; omitted -> billing-not-configured), optional `STRIPE_API_BASE_URL`, `STRIPE_PORTAL_RETURN_URL`, `STRIPE_TIMEOUT_SECONDS`, `STRIPE_WEBHOOK_TOLERANCE_SECONDS`; webhook URL `https://sb-test.kerkhoff.es/api/webhooks/stripe` |
| API auth | `API_JWT_AUDIENCE`, `INTERNAL_SERVICE_TOKEN` / mTLS settings |
| S3 | `S3_ENDPOINT`, `S3_SIGNING_ENDPOINT` (unused since ADR 0058), `S3_REGION`, `S3_BUCKET`, `S3_PATH_STYLE`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` (Silo values and secret placement: [silo-setup.md](silo-setup.md)). Uploads and downloads go through the API only (ADR [0058](decisions/0058-attachments-via-api-only.md)); no bucket CORS rule is required. |
| Realtime | `REALTIME_URL` (public `wss://` URL given to clients), `REALTIME_SECRET` (shared HS256 token signing key and HMAC snapshot-callback key), `REALTIME_TTL_SECONDS` (default 900); realtime server also uses `API_BASE_URL`, `PORT`, `REALTIME_DEBOUNCE_MS`, `REALTIME_MAX_DEBOUNCE_MS` |
| AI credentials | `AI_CREDENTIAL_ENCRYPTION_KEY` (sealed base64 32-byte AES-256-GCM key), `AI_CREDENTIAL_KEY_ID` (default `v1`), optional `AI_CREDENTIAL_PREVIOUS_KEYS` JSON map for rotation; provider base URL overrides for testing; no project provider keys |
| Local models | `LOCAL_MODEL_CACHE_DIR` (default fastembed cache; `/models/fastembed` in the cluster), mounted writable cache volume for `intfloat/multilingual-e5-small` and `ms-marco-MiniLM-L-6-v2`; no GPU required |
| Search projection | `MEILISEARCH_URL`, `MEILISEARCH_API_KEY` (master/admin key used server-side to derive the search-only key; or static `MEILISEARCH_SEARCH_KEY`), `MEILISEARCH_ENABLED` feature flag |
| Search | `SEARCH_PROVIDER`, `SEARCH_URL`, `SEARCH_API_KEY` |
| AI | `AI_PLATFORM_ENABLED` (optional kill switch), `AI_CREDENTIAL_ENCRYPTION_KEY`/KMS key reference, provider registry and price catalog config. No platform-owned provider API keys (AI is BYO per user/tenant). |
| Jobs | job-system connection/config per chosen system |
| Observability | `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_SERVICE_NAME`, sampling settings |

Rules:

- Secrets live in the runtime secret store, injected at deploy time; never
  committed or baked into images.
- Web app receives only public configuration and server-side secrets needed
  by the BFF; no database or S3 credentials.
- Feature flags allow disabling external systems (search, realtime, AI
  platform) without code changes. Platform config never contains project AI
  provider keys; users/tenants supply credentials through the encrypted
  settings flow.
- Per-tenant limits have global defaults and optional overrides.

## Release and migrations

- Build immutable images tagged by commit; deploy API and workers from the
  same revision; web from the same revision.
- Run Alembic migrations as a one-off job before rolling out the new API.
- Use expand/contract migrations: add nullable columns/new tables first,
  deploy code, backfill, remove old fields in a later release.
- Never run destructive migrations in the same release as the code that
  stops using the old shape.
- Schema/RLS changes include isolation tests and are reviewed by a second
  person when possible.
- Rollback: redeploy previous image; forward-fix migrations because database
  rollbacks are risky. Document per-migration rollback notes.

## Backups and disaster recovery

- PostgreSQL: automated backups plus point-in-time recovery where the hosting
  supports it. Verify restores on a schedule, not only backup jobs.
- S3: bucket policy/versioning aligned with Silo capabilities; tenant data
  deletion must still purge all versions or mark them for expiry.
- Job system and realtime state are derivable; Postgres and S3 are the
  recovery priorities.
- Proposed initial targets (confirm with hosting): RPO ≤ 15 minutes for
  Postgres via PITR, RTO ≤ 4 hours. Record final values in an ADR.
- Tenant export is an owner feature, not a substitute for backups.

## Scaling and reliability

- Web, API and workers are stateless and horizontally scalable.
- Database connections pooled; verify transaction-scoped `SET LOCAL` behavior
  with the chosen pooler.
- Separate heavy embedding/vector work from interactive API load via queues
  and rate limits.
- Per-tenant concurrency and quota limits protect shared capacity.
- Read replicas only if needed and only with RLS preserved; avoid complexity
  until measurements justify it.

## Networking and security

- TLS everywhere; database, search engine and internal services on private
  networks.
- Outbound allowlist for S3/Silo, realtime, job system, SMTP and registered
  AI provider endpoints (selected by users/tenants); no arbitrary outbound
  provider URLs unless custom endpoints are approved.
- Inbound only web and BFF on HTTPS; webhook endpoints verify signatures
  (Stripe, realtime, job system).
- Security headers (CSP, HSTS, frame ancestors) set at the web edge; calibrate
  CSP for the TipTap editor and realtime websockets.
- No directory listing or public bucket access.

## Cost guardrails

- The platform pays no AI provider bills: AI is bring-your-own (ADR
  [0005](decisions/0005-byo-ai-usage-ledger.md)) and disabled until a
  user/tenant configures a provider. Platform-side orchestration costs are
  bounded by rate limits and optional platform kill switch.
- User/tenant AI usage is tallied in the usage ledger (tokens, requests,
  estimated cost from the versioned price catalog). Optional soft/hard
  budgets protect the credential owner from unexpected bills.
- Embedding jobs exist only after explicit opt-in, are batched and skip
  unchanged chunks.
- Optional search engine enabled only when the baseline FTS is insufficient
  or the feature is budgeted.
- Export bundles expire and are deleted.

## SaaS subscription tiers

- Business model is SaaS with subscription tiers (ADR
  [0003](decisions/0003-saas-subscription-tiers.md)); exact plans, prices,
  limits and billing provider are defined before public launch.
- Each tenant has a tier and derived entitlements: storage/data volume
  (notes, versions, attachments), optional platform AI usage caps/features,
  and other limits. AI provider bills are paid by the credential owner to
  their provider, not by the platform.
- Quotas are enforced server-side by the API and workers. Over-quota rejects
  new writes, uploads or AI calls with a clear message and never deletes
  retained data (ADR
  [0004](decisions/0004-unlimited-data-retention.md)).
- Tier changes from billing provider webhooks or operator overrides are
  idempotent, authorized and audited.
- Per-tenant usage accounting and the AI usage ledger support quota display,
  billing alerts and capacity planning; telemetry stores aggregates, not
  content.

## Open decisions

- Hosting platform details and registry/ingress setup.
- Managed vs self-hosted PostgreSQL and job system.
- Silo bucket provisioning details and versioning policy.
- Domains, TLS/cert management and email/push providers.
- Final RPO/RTO targets.
