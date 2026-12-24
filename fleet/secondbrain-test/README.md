# secondbrain-test — Phase 1–4 test deployment

Runs Second Brain Phases 1–4 on the `spainip-k3s` cluster in the
`secondbrain-test` namespace, in the `kerk1v` Fleet workspace.

Public URL: **https://sb-test.kerkhoff.es**

The Fleet GitRepo registration lives in `spainip/infra` at
`fleet/secondbrain-test-gitrepo.yaml` (repo `kerk1v/second-brain`, branch
`main`, path `fleet/secondbrain-test`).

## What runs

| Resource | Image | Purpose |
| --- | --- | --- |
| `Deployment/secondbrain-postgres` | `pgvector/pgvector:pg16` (digest pinned) | PostgreSQL 16 + pgvector, owner role for migrations |
| `Deployment/secondbrain-api` | `ghcr.io/kerk1v/second-brain-api` (digest pinned) | FastAPI API; init container runs `alembic upgrade head` |
| `Deployment/secondbrain-worker` | same API image (digest pinned) | Temporal worker + outbox relay, runs `python -m app.worker` |
| `Deployment/secondbrain-temporal` | `temporalio/auto-setup:1.29.7` (digest pinned) | Self-hosted Temporal server; init container creates `temporal`/`temporal_visibility` DBs |
| `Deployment/secondbrain-temporal-ui` | `temporalio/ui:2.61.0` (digest pinned) | Temporal UI, internal service only (not in Ingress) |
| `Deployment/secondbrain-web` | `ghcr.io/kerk1v/second-brain-web` (digest pinned) | Next.js app + BFF proxy |
| `Deployment/secondbrain-realtime` | `ghcr.io/kerk1v/second-brain-realtime` (digest pinned) | Self-hosted Hocuspocus/Yjs realtime server (Phase 3) |
| `Deployment/secondbrain-clamav` | `clamav/clamav:1.5.5-debian-unprivileged` (digest pinned) | Separate ClamAV scanner container (TCP 3310, ADR 0064); infected uploads deleted immediately |
| `Deployment/secondbrain-meilisearch` | `getmeili/meilisearch:v1.60.2` (digest pinned) | Optional derived search projection (Phase 4); never authoritative |
| `Service/secondbrain-postgres` | — | `:5432` inside the namespace |
| `Service/secondbrain-api` | — | `:8000`, not exposed publicly |
| `Service/secondbrain-web` | — | `:3000`, routed by Traefik |
| `Service/secondbrain-realtime` | — | `:1234`, exposed only through the `/realtime` WebSocket route |
| `Service/secondbrain-clamav` | — | `:3310` inside the namespace; used by the API via clamd INSTREAM |
| `Service/secondbrain-meilisearch` | — | `:7700` inside the namespace (not exposed publicly) |
| `Service/secondbrain-temporal` | — | `:7233` inside the namespace |
| `Service/secondbrain-temporal-ui` | — | `:8080` inside the namespace |
| `IngressRoute/secondbrain-test` | — | `sb-test.kerkhoff.es` (web) and `/realtime` (WebSocket to realtime), TLS via `acmeresolver` |
| `PersistentVolumeClaim/secondbrain-postgres-data` | 5Gi `retained-local-path` | PostgreSQL data |
| `PersistentVolumeClaim/secondbrain-meilisearch-data` | 2Gi `retained-local-path` | Meilisearch projection data (rebuildable) |
| `PersistentVolumeClaim/secondbrain-clamav-data` | 2Gi `retained-local-path` | ClamAV signature database (refreshed by FreshClam) |
| `SealedSecret/secondbrain-secrets` | — | PostgreSQL/API passwords, URLs, dev session secret, Silo `S3_ACCESS_KEY_ID`/`S3_SECRET_ACCESS_KEY`, `REALTIME_SECRET`, `AI_CREDENTIAL_ENCRYPTION_KEY`, `MEILISEARCH_MASTER_KEY` |
| `SealedSecret/secondbrain-assistant` | — | `ASSISTANT_SERVICE_TOKEN` shared secret between the API credential broker and the Next.js BFF (Phase 5) |
| `SealedSecret/secondbrain-accounts` | — | `SMTP_USERNAME`, `SMTP_PASSWORD` for mailcow (transactional e-mail) and `BOOTSTRAP_ADMIN_PASSWORD` for the operator account |
| `SealedSecret/secondbrain-stripe` | — | `STRIPE_SECRET_KEY` (restricted test-mode key) and `STRIPE_WEBHOOK_SECRET` for Stripe Billing, read by the API; webhook endpoint `https://sb-test.kerkhoff.es/api/webhooks/stripe` (checkout.session.completed, customer.subscription.*, invoice.paid, invoice.payment_failed). Stripe test mode is active; live mode needs live keys |

The API connects to PostgreSQL as `secondbrain_app` (`NOSUPERUSER`,
`NOBYPASSRLS`); Alembic runs as `postgres` in the API init container. Forced
RLS policies are enabled by migrations `0001_initial`, `0002_phase2`,
`0003_phase3` and `0004_phase4`.

## Authentication

This deployment runs `AUTH_MODE=local` (ADR 0039): email/password accounts
with e-mail verification, password recovery and invitations sent through the
mailcow SMTP server (`mail.spainip.es`, mailbox `secondbrain@conxtor.com`,
sealed in `secondbrain-accounts`). The operator account
`volker@kerkhoff.es` (global admin console at `/admin`) is bootstrapped from
`BOOTSTRAP_ADMIN_EMAIL`/`BOOTSTRAP_ADMIN_PASSWORD`; its credentials are kept
only in the owner's local, gitignored `.local/admin-credentials.txt`.
`AUTH_MODE=dev` (open e-mail sign-in) remains available for tests and is
rejected in production. User management is local to the application.

This is a public URL. Store only test data in this namespace.

## Secrets

`fleet/secondbrain-test/sealedsecret.yaml` is sealed to the in-cluster
`sealed-secrets-controller` (namespace `kube-system`) and contains:

- `POSTGRES_PASSWORD`, `APP_DB_PASSWORD`
- `DATABASE_URL`, `DATABASE_MIGRATION_URL`
- `DEV_SESSION_SECRET`
- `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`
- `REALTIME_SECRET` — shared HS256 key for realtime room tokens (API signs,
  realtime server verifies) and HMAC-SHA256 key for snapshot callbacks
  (realtime server signs, API verifies)
- `AI_CREDENTIAL_ENCRYPTION_KEY` — base64 32-byte AES-256-GCM key encrypting
  BYO provider credentials (`AI_CREDENTIAL_KEY_ID=v1`; rotation via
  `AI_CREDENTIAL_PREVIOUS_KEYS`)
- `MEILISEARCH_MASTER_KEY` — Meilisearch master key; the API derives and
  caches a search-only key from it at runtime (never sent to the browser)

To rotate, seal a new SealedSecret with the controller certificate and
`kubeseal --format yaml --cert ...`, then update the DB passwords or session
secret accordingly. Never commit plaintext credentials.

## Silo object storage

Phase 2 attachments use the cluster's Silo S3 service. Bucket
`secondbrain-test` (private, no versioning), policy `secondbrain-test-only`
and user/access key `secondbrain-test` are provisioned. The API and worker
receive the in-cluster endpoint (`http://silo.silo.svc.cluster.local:9000`),
the public signing endpoint (`https://silo-api.spainip.es`) and the sealed S3
credentials. Full commands, policy JSON, rotation and verification are in
[docs/silo-setup.md](../../docs/silo-setup.md).

## Deploying changes

```sh
kubectl kustomize fleet/secondbrain-test > /dev/null
git push origin main
```

CI builds images on `main` as
`ghcr.io/kerk1v/second-brain-{api,web,realtime}`. Bump the digest pins in
`api.yaml`, `worker.yaml` (API image), `web.yaml` and `realtime.yaml` after
CI finishes, then push. The Meilisearch image is pinned in
`meilisearch.yaml`.
Fleet polls the repository; to force an immediate sync:

```sh
kubectl annotate gitrepo -n kerk1v secondbrain-test \
  fleet.cattle.io/force-sync="$(date -u +%Y%m%d%H%M%S)" --overwrite
```

Verify:

```sh
kubectl -n kerk1v get gitrepo secondbrain-test
kubectl -n secondbrain-test get deploy,pod,pvc,svc,ingressroute,sealedsecret
curl -I https://sb-test.kerkhoff.es/
```

## Database access and backup

The database is not exposed outside the cluster. For inspection:

```sh
kubectl -n secondbrain-test exec deploy/secondbrain-postgres -- \
  psql -U postgres -d secondbrain -c '\dt'
```

Dump:

```sh
kubectl -n secondbrain-test exec deploy/secondbrain-postgres -- \
  sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U postgres secondbrain' > secondbrain.sql
```

## Troubleshooting

- `kubectl -n secondbrain-test logs deploy/secondbrain-api` and
  `kubectl -n secondbrain-test logs deploy/secondbrain-api -c migrate` for API
  and migration failures.
- `kubectl -n secondbrain-test logs deploy/secondbrain-web` for BFF errors.
- `kubectl -n secondbrain-test logs deploy/secondbrain-realtime` for WebSocket
  auth, room sync and snapshot errors.
- `kubectl -n secondbrain-test logs deploy/secondbrain-meilisearch` for search
  projection issues; Postgres FTS remains the fallback when it is unavailable.
- `kubectl -n secondbrain-test logs deploy/secondbrain-clamav` for ClamAV
  signature updates and scan-daemon startup; `echo PING | nc localhost 3310`
  inside the pod must return `PONG`.
- `kubectl -n secondbrain-test logs deploy/secondbrain-worker` for embedding,
  backfill/re-embed, search reindex and outbox relay errors.
- `kubectl -n secondbrain-test get sealedsecret secondbrain-secrets` shows
  whether the controller decrypted the Secret in this namespace.
