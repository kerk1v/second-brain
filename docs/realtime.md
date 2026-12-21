# Realtime and sync

**Status:** Phase 3 implemented and verified on the test deployment. Decision
records: ADRs [0020](decisions/0020-realtime-provider-self-hosted.md) and
[0021](decisions/0021-phase3-collaboration-presence-offline.md). The
sections below keep the original design rationale; concrete implementation
details are in [Implementation (Phase 3)](#implementation-phase-3).

Live collaboration and cross-device synchronization use **Yjs** CRDTs with a
**self-hosted Yjs realtime server in k3s** (ADR 0020). Single-user editing
must not depend on a realtime provider being configured; the Phase 2
debounced-save path remains the fallback.

## Phase 3 decisions (ADR 0021)

- **Collaboration on all notes by default**: every note opens in a Yjs room
  for members; viewers join read-only.
- **Presence**: collaborator names/avatars and cursors are shown for members
  by default; Focus Mode hides presence for that user; viewers do not
  broadcast cursors.
- **Snapshots**: live state is snapshotted to Postgres after 3–5 s idle
  (approximately 4 s) and when the last client disconnects; unchanged content
  hashes are skipped; explicit Save also snapshots.
- **Offline scope**: the last ~20 opened notes per user/workspace are cached
  in IndexedDB for offline editing; new notes can be created offline with
  local draft IDs and sync on reconnect. Notes beyond the recent cache are
  not available offline automatically.

## Why Yjs

- Conflict-free merging for concurrent edits and offline reconnection.
- Rich-text bindings for BlockNote's ProseMirror/TipTap-based editor exist
  through Yjs providers; verify the supported binding for the pinned
  BlockNote version at implementation time.
- Local persistence via IndexedDB enables offline editing and fast reloads.
- Presence/awareness is separate from document state and can be hidden in
  Focus Mode.

## Provider options

| Aspect | Liveblocks | PartyKit |
| --- | --- | --- |
| Model | Managed realtime service with hosted Yjs rooms and auth helpers | Open-source room server framework deployed to Cloudflare or self-hosted |
| Operations | Provider operates rooms, scaling and persistence | Team operates deployment, storage and scaling |
| Auth integration | Provider SDK; token endpoint still validated by our API | Custom token/connection auth on the room server calling our API |
| Data location/control | Managed regions per contract; verify before production | Self-hosted option gives full control; verify runtime constraints |
| Cost/scaling | Evaluate pricing at expected room counts | Evaluate hosting costs and limits |
| Lock-in | Provider-specific APIs | Open protocol, portable room code |

Evaluation criteria: tenant-scoped authorization, data residency, cost at
expected concurrency, offline and reconnect behavior, snapshot export to
Postgres, and operational burden. Record the decision in an ADR.

## Architecture

1. **Document room:** one Yjs document per note, named
   `tenant:<tenant_id>:doc:<document_id>` (or the provider's equivalent
   namespaced room ID).
2. **Token issuance:** the browser asks the Python API for a realtime token
   or connection credential. The API verifies session, membership, role and
   document access, then mints a short-lived token limited to that room and
   mode (`read` for viewers, `read/write` for members).
3. **Sync:** the browser connects with the Yjs provider, loads from local
   IndexedDB if present, syncs with the room, and renders updates in
   BlockNote.
4. **Persistence:** the room is the live transport; Postgres remains the
   canonical store. A snapshot callback/webhook or worker periodically
   writes the Yjs state converted to BlockNote JSON into `documents` as a new
   version. The callback is authenticated and carries tenant/document IDs
   that must match the payload's target.
5. **Single-user fallback:** if no realtime provider is configured, the
   editor uses debounced saves against the API with optimistic concurrency
   (see [editor.md](editor.md)). The UI does not advertise collaboration.

## Presence and awareness

- Collaborator name, color and cursor position use Yjs awareness; nothing is
  persisted to Postgres.
- Presence is visible only inside the authorized room.
- Focus Mode can hide collaborator cursors and presence to reduce
  distraction.
- No camera, audio, screen sharing or notification of presence outside the
  workspace.

## Offline behavior

- `y-indexeddb` (or equivalent) persists the local Yjs document per user and
  tenant, partitioned so workspace switches never mix data.
- On reconnect, Yjs merges local and remote updates automatically.
- Offline creation of new documents is queued and synced; the UI marks new
  local notes as `queued offline` until the API creates the server record.
- Attachments upload only when online; placeholders persist locally with
  clear queued/failed states.
- Schema validation runs when converting a Yjs snapshot to the stored
  BlockNote wrapper; invalid snapshots are rejected and reported rather than
  overwriting the last valid version.

## Snapshot and version flow

- Trigger a snapshot after a quiet period (proposed 3–5 seconds), on explicit
  save, and when the last active connection disconnects.
- If the serialized content hash equals the latest stored version, skip the
  write.
- Otherwise write a new `document_versions` row and update `documents` under
  tenant context, incrementing `version`; writes are idempotent per snapshot
  identifier.
- Version history remains readable even if the realtime provider changes;
  Postgres holds the canonical snapshots.

## Security and isolation

- Room identifiers include the tenant; the provider never grants access
  based on a client-supplied room ID alone.
- Tokens are short-lived; after membership removal or role downgrade, new
  tokens are denied and existing connections are closed where the provider
  supports revocation (verify in evaluation). Worst-case exposure is bounded
  by token TTL.
- No cross-tenant presence, discovery or room listing.
- Realtime traffic is encrypted in transit. End-to-end encryption is not
  supported (decided in [ADR 0002](decisions/0002-no-end-to-end-encryption.md))
  because server-side search, embeddings and AI require reading content;
  state this in the privacy documentation.
- Payload size and update rate limits prevent abuse; oversized documents are
  rejected with a clear error.

## Observability

- Metrics: active rooms, connected users, sync latency, snapshot success and
  failure, reconnect rate, provider errors.
- Trace snapshot callbacks and API token issuance. Never record document
  content, presence names or cursors in telemetry.

## Testing

- Provider contract tests: connect, authorize, deny viewer write, reject
  cross-tenant token, revoke/expire behavior.
- Offline merge tests: edit same document in two clients while offline, merge
  on reconnect, verify expected CRDT result and persisted version.
- Snapshot idempotency, validation and conflict tests.
- Token issuance tests for every role and membership state.
- Load test for expected concurrent rooms before launch; verify provider
  limits.

## Implementation (Phase 3)

- **Server:** `services/realtime`, a pnpm workspace package using Hocuspocus
  v4 with a ProseMirror/TipTap schema (`@tiptap/core`, StarterKit, list,
  image, text-align extensions) and `@tiptap/y-tiptap` conversions, bundled by esbuild to
  `dist/server.mjs` and shipped as `ghcr.io/kerk1v/second-brain-realtime`
  (non-root, read-only rootfs). Environment: `PORT` (default 1234),
  `API_BASE_URL` (`http://secondbrain-api:8000`), `REALTIME_SECRET`
  (shared HS256 signing key), `REALTIME_DEBOUNCE_MS` (4000),
  `REALTIME_MAX_DEBOUNCE_MS` (10000).
- **Routing:** `wss://sb-test.kerkhoff.es/realtime` via the web
  `IngressRoute` (`Host` + `PathPrefix(/realtime)` route to
  `secondbrain-realtime:1234`); Hocuspocus accepts the WebSocket upgrade on
  that path. The API tells clients the public URL through `REALTIME_URL`.
- **Rooms and tokens:** room name `tenant:<tenant_id>:doc:<document_id>`.
  The API mints HS256 tokens (issuer `second-brain-api`, audience
  `second-brain-realtime`, claims `sub`, `tenant_id`, `document_id`, `room`,
  `readonly`, `name`, `color`, TTL `REALTIME_TTL_SECONDS` default 900) from
  `POST /v1/workspaces/{tenant}/documents/{doc}/realtime-token` after normal
  membership checks; viewers get `readonly: true`. The server verifies
  signature, issuer/audience, expiry and that the token room matches the
  WebSocket room, then applies `readOnly` and rejects stateless snapshots
  from read-only connections.
- **Fragment and seeding:** ProseMirror state lives in the Yjs fragment
  `default` (TipTap convention). On load the server applies persisted Yjs
  state from `realtime_document_states` when present, otherwise seeds from the
  current v2 document (`doc`) using the TipTap ProseMirror schema. Migration
  `0007_phase4_editor_v2` clears old BlockNote XML states; clients use a
  versioned IndexedDB database name (`secondbrain-yjs-v2-…`). If the live
  realtime server is not configured in the web app (token endpoint
  unavailable), the editor falls back to the debounced-save path.
- **Snapshots:** `onStoreDocument` (4 s debounce, 10 s max) and explicit
  Save / final page hide convert the Yjs fragment to ProseMirror JSON (`doc`)
  and `POST /v1/realtime/snapshot` with an HMAC-SHA256
  `x-realtime-signature` and service token; the API stores the block JSON as
  a new `document_versions` row with source `realtime` (hash dedupe skips
  unchanged content) and upserts the Yjs state bytes so reconnects merge
  without duplicating blocks. A stateless `{"type":"snapshot"}` message forces
  a store and returns `{"type":"snapshot-ack","status":...}`.
- **Service endpoints:** `POST /v1/realtime/snapshot`, and
  `GET /v1/realtime/documents/{tenant}/{doc}` (service token
  `x-realtime-token`) for server-side loading; document version reads through
  the normal API.
- **Client:** `apps/web/src/components/collaborative-surface.tsx` uses
  `HocuspocusProvider` + `y-indexeddb` + TipTap `Collaboration`,
  broadcasts awareness `user` (id, name, color), shows presence and maps
  socket status to synced/connecting/offline labels in the active language.
  Focus Mode hides presence and cursors; viewers do not render cursors.
  `src/lib/collab-provider.ts` creates the provider with an explicit
  `HocuspocusProviderWebsocket` (`autoConnect: false`), attaches the provider
  and connects once; the status callback reads the provider through a mutable
  ref. This avoids an initial Connecting-status TDZ throw and the provider
  v4 double-connect, either of which closed the first socket while the server
  was still seeding the document and caused duplicated note content.
- **Offline:** `src/lib/offline-cache.ts` tracks the most recent 20 opened
  notes per user/workspace (LRU, evicts IndexedDB stores beyond the cap);
  `src/lib/offline-drafts.ts` and `/app/[workspace]/draft/[draftId]` hold
  offline-created notes in localStorage and sync them on reconnect.
- **Database:** migration `0003_phase3` adds `realtime_snapshots` and
  `realtime_document_states`, both tenant-scoped with forced RLS and runtime
  grants.
- **Ops:** deployment and secret wiring are in
  [deployment.md](deployment.md); tests in [testing.md](testing.md).

## Open decisions

- A formal load test at expected concurrent rooms before launch has not
  been run. Version retention for live snapshots follows unlimited retention
  (ADR 0004); no additional open decision.
