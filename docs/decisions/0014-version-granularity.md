# 0014 — Document version granularity: debounced save and session end

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Phase 2 adds BlockNote editing and version history. Retention is unlimited
(ADR [0004](0004-unlimited-data-retention.md)), so snapshot frequency affects
row count and history usefulness. Open question: Q12.

## Options considered

1. Debounced save + session end, skipped when content hash is unchanged.
2. Time-based snapshots during editing plus session end.
3. Explicit manual save only.
4. Every debounced save plus time-based snapshots.

## Decision

Create document versions on the **debounced save and at session end**,
deduplicated by content hash:

- Debounced save (proposed 800 ms after the last change, plus flush on blur,
  route change and `pagehide`) writes the document and creates a version when
  the title/content hash differs from the latest stored version.
- Session end flushes any pending change and snapshots if changed.
- Explicit manual save also snapshots if changed.
- Unchanged saves (same content hash) do not create rows or increment
  `version`.
- Restore creates a new version; history is never rewritten.
- Retention remains unlimited while the workspace exists (ADR 0004).

## Consequences

- History granularity follows edit sessions rather than every keystroke or a
  fixed timer; typing bursts collapse into one version.
- Conflict detection still uses the optimistic `version` counter.
- Background time-based snapshots are not needed; Phase 3 Yjs snapshots follow
  the same content-hash dedupe rule.

## Verification

- Tests cover changed vs unchanged saves, debounce flush events, session-end
  snapshot, version numbering, hash dedupe and restore-as-new-version.
