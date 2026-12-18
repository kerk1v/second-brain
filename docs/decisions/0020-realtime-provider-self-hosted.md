# 0020 — Realtime provider: self-hosted Yjs server in k3s

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Phase 3 adds live collaboration and offline editing using Yjs CRDTs. A
realtime provider must carry Yjs updates, presence and awareness between
clients, and hand snapshots back to the API. Open question: Q4.

## Options considered

1. **Self-hosted in k3s** — run an open-source Yjs server (PartyKit self-hosted
   or Hocuspocus/y-websocket) inside the `secondbrain-test` namespace. No
   external account or credentials, room state stays in the cluster, matches
   the self-hosted Temporal/Silo pattern, and fits the existing Fleet bundle.
2. **Liveblocks (SaaS)** — managed Yjs rooms, presence and auth helpers;
   requires a Liveblocks account/keys and a data-residency/cost review.
3. **PartyKit Cloud (Cloudflare)** — managed PartyKit rooms; requires a
   PartyKit/Cloudflare account and keys.

## Decision

Use a **self-hosted Yjs realtime server in k3s** in the `secondbrain-test`
namespace, deployed as part of this repository's Fleet bundle.

- Exact server implementation (PartyKit self-hosted vs Hocuspocus/y-websocket)
  is an implementation detail to settle in the first Phase 3 work chunk after
  verifying the Yjs client binding supported by the pinned BlockNote version.
  The server must support: Yjs document rooms, awareness/presence, per-room
  authorization via short-lived API-issued tokens, read-only (viewer) rooms,
  persistence/snapshot hooks to the API, and TLS/WebSocket routing through the
  cluster's Traefik ingress.
- Room identity stays tenant/document scoped:
  `tenant:<tenant_id>:doc:<document_id>` (or the equivalent server room ID).
- The API verifies membership, role and document access before minting a
  short-lived room token (`read` for viewers, `read/write` for members).
- Snapshots are posted back to the API (signed/authenticated callback) or
  produced by a worker; Postgres remains canonical.
- The server is internal or exposed only through Traefik on a dedicated
  WebSocket route; no admin UI or debug endpoint is publicly reachable.
- No external SaaS keys are required.

## Consequences

- Phase 3 adds a self-hosted realtime Deployment/Service and possibly a public
  `wss://` route on the test domain; resource requests/limits and liveness
  probes are added.
- Local Compose adds the same server for development; tests use fake/in-memory
  rooms or the real server where practical.
- Operational responsibility (upgrades, metrics, backups of authoritative
  state) stays with the cluster; Postgres snapshots remain the recovery
  source.
- Switching to a managed provider later would be an ADR change; the room and
  client protocols remain Yjs-compatible.

## Verification

- Provider contract tests: connect, authorize, deny viewer write, reject
  cross-tenant token, token expiry/revocation behavior.
- A two-client live edit syncs and snapshots to Postgres through the API.
- The test deployment runs the realtime server in `secondbrain-test`; a worker
  load test confirms expected concurrency limits.
