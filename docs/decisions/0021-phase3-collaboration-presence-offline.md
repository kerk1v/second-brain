# 0021 — Phase 3 collaboration scope, presence, snapshot cadence and offline scope

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Phase 3 covers live collaboration, presence and offline editing. The roadmap
and [realtime.md](../realtime.md) left several product decisions open:
whether collaboration is on for every note, what presence is shown by
default, how often live state is snapshotted to Postgres, and how much should
work offline.

## Options considered

1. **Collaboration scope** — all notes live by default; opt-in per note; only
   when two or more members open the note.
2. **Presence** — names + cursors; avatars only; off by default.
3. **Snapshot cadence** — 3–5 s idle + disconnect; 10–15 s idle + disconnect;
   explicit save + disconnect only.
4. **Offline scope** — recent notes (~20) + new notes created offline; all
   notes in workspace; manual per-note offline.

## Decision

- **Collaboration is on for all notes by default.** Every note opens in a Yjs
  room for workspace members. Viewers join read-only. Single-user behaviour
  remains indistinguishable in the UI except for the live sync state, and the
  Phase 2 debounced-save path remains as fallback when the realtime provider
  is unavailable or not configured.
- **Presence default: collaborator names/avatars and cursors.** Shown for
  members in the shared room. Focus Mode hides presence for that user.
  Viewers are read-only and do not broadcast cursors. No presence outside the
  authorized room; no presence in telemetry.
- **Snapshots: 3–5 s idle + disconnect.** After 3–5 seconds without edits
  (proposed 4 s) and when the last active client disconnects, the live state
  is converted to the stored BlockNote wrapper, validated, deduplicated by
  content hash and persisted as a `document_versions` row; unchanged hashes
  are skipped. Explicit Save also snapshots. Snapshot writes are idempotent
  and authenticated; failures are retried and surfaced in telemetry, not as
  modal dialogs.
- **Offline scope: recent notes (~20 per user/workspace) plus new notes
  created offline.** Recently opened notes are cached in IndexedDB for
  offline editing; edits merge on reconnect via Yjs. New notes can be created
  offline with local draft IDs and become server documents on reconnect (with
  visible queued state). Notes beyond the recent cache are not available
  offline automatically; a per-note download is out of scope for Phase 3.

## Consequences

- BlockNote's Yjs collaboration binding must be wired for every editor
  instance; read-only enforcement is both token-based and editor-based.
- IndexedDB usage grows with recently opened notes; eviction follows an LRU
  policy and workspace-scoped partitioning so switching workspaces never mixes
  data.
- Offline creation needs a local-draft → server-document reconciliation path
  with idempotency keys.
- Presence visibility settings (Focus Mode, optional hide) and explicit
  sync/offline/queued states are part of the Phase 3 acceptance checklist.

## Verification

- Two clients edit the same note live and offline, merge on reconnect, and
  the snapshot is persisted as a new version with the expected content.
- Viewer tokens cannot write and the editor is read-only; Focus Mode hides
  presence; presence/cursors never enter telemetry.
- Offline queue/LRU tests and queued offline-creation reconciliation tests.
