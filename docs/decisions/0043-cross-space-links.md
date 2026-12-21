# 0043 — Cross-space links between notes

- Status: Accepted; implementation in progress
- Date: 2026-12-21
- Deciders: repository owner (kerk1v)

## Context

A **space** is an optional folder-like grouping of notes inside a workspace
(tenant). A note can live in a space or in the Inbox (`space_id` is null).
Link storage (`document_links`) and all link consumers (link sync, graph,
backlinks, search) are scoped to the workspace/tenant, not to a space, but
the behaviour was implicit and untested: the editor note picker did not show
which space a target belonged to, title-based resolution was nondeterministic
when two notes in different spaces shared a title, and rename propagation
could retarget a link that already pointed at another note with the same
title.

The owner asked to allow cross-space links between notes, document it, and
implement it.

## Decisions

- **Links are workspace-scoped, not space-scoped.** A note in Space A may link
  to a note in Space B or in the Inbox, and vice versa. Filtering the Notes
  list by space never blocks link creation, resolution, graph edges or
  backlinks. Links between different workspaces (tenants) remain forbidden:
  every query is tenant-scoped through forced RLS, and a foreign document id
  never resolves (it stays an unresolved ghost link by title).
- **Link picker is cross-space by default.** The editor note picker searches
  all notes in the workspace regardless of the current space, displays each
  result's space name (or **Inbox** when the note has no space), and offers an
  optional **Filter by space** select that starts at **All spaces** and can be
  narrowed to one space. Selecting a note in another space inserts the same
  inline `wikiLink` node and navigates within the same workspace.
- **Deterministic title resolution with same-space preference.** When a link
  without a usable id (typed `[[Title]]` or a dead id) matches several live
  notes with the same title, the target is chosen by: (1) a note in the same
  space as the source note (Inbox counts as its own space), (2) the most
  recently updated note, (3) the highest document id. A `wikiLink` node with a
  live `documentId` always links directly to that document, regardless of
  space.
- **Rename propagation is conservative.** Renaming a note resolves links that
  are still unresolved or already point at the renamed document; it never
  retargets a link that already points at another live note with the same
  title.
- **Moving notes does not break links.** Changing a note's `space_id` or
  deleting a space (which moves its notes to the Inbox) keeps all links and
  graph edges intact.
- **Graph and backlinks include cross-space links.** The local graph traverses
  links across spaces within the workspace, the workspace graph includes
  cross-space edges, the backlinks endpoint returns source notes from any
  space (with their `space_id`), and the editor backlinks panel labels the
  source note's space (or Inbox).
- The local graph still does not derive extra edges from space membership;
  only explicit links (`wiki` / `mention`) are edges (ADR 0023 unchanged).

## Consequences

- Notes organized in separate spaces can reference each other freely; spaces
  remain an organizational view, not a connectivity boundary.
- Duplicate titles across spaces resolve predictably to a same-space note
  first, and the picker lets users disambiguate by seeing the space label.
- No schema migration is needed: `document_links` already carries
  `tenant_id` only and its foreign keys are tenant-scoped.
- Tenant isolation is unchanged; cross-tenant links remain a tested denial.

## Verification

- Backend tests: cross-space link by id and by title appears in
  `document_links`, local graph, workspace graph and backlinks; duplicate
  titles prefer the source note's own space and otherwise the most recently
  updated note; rename does not retarget links already resolved to another
  same-title note; space deletion keeps links; document list without
  `space_id` (link picker query) spans all spaces while `space_id` filters to
  one; cross-tenant ids stay unresolved.
- Web tests: picker shows notes from multiple spaces with space/Inbox labels,
  filters by space through `space_id`, and still searches across spaces;
  backlinks panel shows the source space label.
- Full checks: API `ruff` and `pytest`; web `tsc --noEmit`, `eslint`,
  `vitest`, `pnpm build`.
