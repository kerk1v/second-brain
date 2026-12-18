# 0009 — Test hosting on k3s and Fleet

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Phase 1 must run on the existing `spainip-k3s` server for testing. The cluster
uses Rancher Fleet, Traefik with ACME, and per-application Kustomize bundles
in the application repository registered by a GitRepo in `spainip/infra`.
Open question: Q14.

## Decision

- **Cluster:** `spainip-k3s` (k3s v1.36.5, single node).
- **Namespace:** `secondbrain-test`, declared in this repository's Fleet
  bundle with `helm.sh/resource-policy: keep` (same pattern as `piwigo`).
- **Fleet workspace:** `kerk1v`. The GitRepo registration lives in
  `spainip/infra` (`fleet/secondbrain-test-gitrepo.yaml`) pointing at
  `https://github.com/kerk1v/second-brain.git`, branch `main`, path
  `fleet/secondbrain-test`, with `keepResources: true` and `correctDrift`.
- **Public URL:** `https://sb-test.kerkhoff.es` via a Traefik `IngressRoute`
  on the `websecure` entry point with `certResolver: acmeresolver`. The
  wildcard `*.kerkhoff.es` resolves to the cluster.
- **Images:** public GHCR images built by GitHub Actions from this repository
  (`ghcr.io/kerk1v/second-brain-api`, `ghcr.io/kerk1v/second-brain-web`),
  pinned by digest in the Fleet manifests.
- **Storage:** PostgreSQL data on a `retained-local-path` PVC with
  `helm.sh/resource-policy: keep`.
- **Secrets:** generated randomly and committed only as SealedSecrets sealed to
  the in-cluster controller (namespace `secondbrain-test`).
- **Auth on the test deployment:** Phase 1 ships Clerk verification and
  webhook sync, but no Clerk account credentials exist for this deployment.
  The test namespace therefore runs `AUTH_MODE=dev` (explicitly non-production
  test sign-in with seeded workspaces). Real Clerk mode is enabled by supplying
  the Clerk environment variables; production must never use dev auth.

## Consequences

- The deployment reuses the cluster's existing ingress, storage class, Fleet
  and GHCR conventions; no cluster-wide changes are required.
- The test URL is public, so it contains only seeded demo data and a visible
  test-mode sign-in. Do not put real user data in `secondbrain-test`.
- Switching to Clerk requires providing `CLERK_ISSUER`, `CLERK_JWKS_URL` (or
  derive from issuer), `CLERK_AUDIENCE`, `CLERK_SECRET_KEY`,
  `CLERK_WEBHOOK_SECRET` and the web publishable/secret keys.

## Verification

- `kubectl -n secondbrain-test get deploy,pod,pvc,ingressroute,sealedsecret`
- `kubectl -n kerk1v get gitrepo secondbrain-test`
- `curl -I https://sb-test.kerkhoff.es/` returns HTTPS with a valid
  certificate and the expected app behavior.
