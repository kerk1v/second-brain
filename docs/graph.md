# Knowledge graph

**Status:** Phase 4 implemented and deployed. Graph API
`GET /v1/workspaces/{tenant}/graph` (local depth 1–2 with ghost nodes for
unresolved wiki links, cap 150; workspace capped at 300 with `total_nodes`,
`truncated`) and the Cytoscape.js view at `/app/{workspace}/graph` with an
always-present accessible connections list are live. Decisions are in ADR
[0023](decisions/0023-phase4-graph-cytoscape-links-capped.md).

The graph view visualizes relationships between documents so users can
rediscover connections. It is an exploration aid, never the only route to a
document and never the primary navigation.

## Phase 4 decisions

- **Rendering library:** Cytoscape.js, dynamically imported, canvas-rendered,
  with the connections/backlinks list as the keyboard-accessible equivalent.
- **Edges:** explicit internal links only (`document_links` with
  `link_type = 'wiki'` or `'mention'`). Tag hub edges, attachment nodes,
  same-space edges and AI-extracted relations are not shown in Phase 4.
- **Views:** local graph around the open note (depth 1 by default, depth 2
  selectable, local node cap 150) plus a bounded workspace graph (default cap
  300 nodes) with filters and truncation metadata.
- Every query is tenant-scoped and excludes soft-deleted documents; node
  payloads contain metadata only, never note bodies.

## Visual presentation

Implemented per ADR [0035](decisions/0035-graph-view-declutter.md):

- **Labels by exception.** All labels show only when the canvas has at most 14
  nodes; otherwise the root note (local scope), the eight highest-degree
  linked notes, hovered nodes and nodes enabled with **Show all labels** are
  labelled. Labels wrap at 120 px with a card-coloured pad and disappear below
  an 8 px effective font size.
- **Hierarchy.** Note nodes are primary-coloured and scale with degree
  (18–40 px); the local root note is 46 px with a thick ring and always
  labelled. Ghost notes are small, card-coloured, dashed and italic. Edges are
  curved arrows at 45% opacity; hovering a node highlights its neighbourhood
  and dims the rest. Colours come from the active theme's CSS variables
  (`primary`, `card`, `foreground`, `muted-foreground`, `border`, `ring`).
- **Layouts.** No animation. Up to 48 visible nodes use a spaced `cose` layout;
  denser views use a `concentric` layout ordered by degree (hubs centre,
  leaves on outer rings).
- **Workspace filtering.** Notes with degree 0 are hidden from the canvas in
  workspace scope by default; **Show unlinked notes** brings them back and a
  status line states how many are hidden. The accessible connections list
  always lists all nodes and edges.
- **Canvas controls.** Taller canvas (32rem, 320 px minimum, 75vh maximum),
  visual legend, **Show all labels**, **Show unlinked notes** (workspace),
  **Zoom in** / **Zoom out** (1.25x steps, 0.2–2.5 range) and **Fit view**.
  Tapping a document node still opens the note; ghost nodes do not navigate.

## What forms an edge

Explicit, user-created relationships first:

1. **Wiki links / mentions** (`document_links` with `link_type = 'wiki'` or
   `'mention'`) — directed edge from source to target. Backlinks are the
   reverse traversal. **These are the only edges in the Phase 4 graph.**
   Links are created from the editor as inline `wikiLink` nodes (toolbar note
   picker or `[[Title]]` input rule) and synced by the API to `document_links`
   (ADR [0032](decisions/0032-wikilink-nodes-editor-graph.md)); plain
   `[[Title]]` text remains supported. Links are workspace-scoped and may
   cross spaces (including the Inbox) — spaces are not a connectivity boundary
   (ADR [0043](decisions/0043-cross-space-links.md)).
2. **Tags** — not a Phase 4 edge; possible later as a toggleable tag hub node.
3. **Attachments / embeds** — not a Phase 4 edge; possible later as a
   toggleable node.
4. **AI-extracted relations** (future, opt-in) — proposed entity/topic edges
   stored separately with provenance (`source = 'ai'`), confidence and
   model metadata. Off by default; user can hide all AI edges. Never merged
   into explicit links.

Unresolved wiki links ("red links") appear as ghost nodes only in local view
and can be clicked to create the target document.

## Storage

- Explicit links live in `document_links` (tenant-scoped, RLS-protected) with
  indexes on `(tenant_id, source_document_id)` and
  `(tenant_id, target_document_id)`.
- Derived tag edges are computed on read from `document_tags` or cached in a
  rebuildable projection; they are not stored as link rows unless needed for
  performance.
- AI relations, if added, use a separate table (for example
  `document_relations`) with `tenant_id`, `source_document_id`,
  `target_document_id`, `relation`, `confidence`, `model`, `created_at`.
- Graph queries are always tenant-scoped and respect soft-deleted documents.

## API shape (proposed)

- `GET /v1/graph?scope=local&document_id=...&depth=1&limit=...` returns nodes
  and edges for the neighbourhood of a document.
- `GET /v1/graph?scope=workspace&limit=...` returns a bounded workspace graph
  (may be sampled when large) or aggregate counts when too large to render.
- Responses are paged/bounded; every node carries document ID, title, type,
  tags summary and degree. No content bodies are returned.
- Backlinks endpoint: `GET /v1/documents/{id}/backlinks` with cursor paging.

## Rendering library

| Option | Strength | Cost |
| --- | --- | --- |
| react-force-graph | React-friendly, WebGL/2D/3D, simple force layouts, lighter integration | Fewer graph algorithms; large graphs still need limits |
| Cytoscape.js | Rich layouts, graph algorithms, mature graph model | Heavier API and bundle; more custom React integration |

**Decision (ADR [0023](decisions/0023-phase4-graph-cytoscape-links-capped.md)):**
use **Cytoscape.js** for both local and workspace views, dynamically imported
with canvas rendering. The earlier react-force-graph proposal was not chosen.

## ADHD-friendly graph constraints

- **Default to local graph** (one hop around the open document or a selected
  note; depth 2 selectable), not a full-workspace hairball. A capped workspace
  graph (default 300 nodes) is also available with filters.
- Hard node limits with a clear message and a list fallback when exceeded
  (decided: 150 nodes local, 300 workspace; verify performance).
- Stable, readable labels on hover/focus; filter by tag, link type, date and
  AI edges.
- Motion off when `prefers-reduced-motion` is set; animations are short and
  never continuous by default.
- No auto-rotating 3D, no layout that shifts continuously while reading.
- Provide **list and table views** of the same relationships; graph is an
  enhancement accessible from the document's connections panel.

## Performance

- Precompute backlink adjacency in SQL with indexed queries; avoid loading
  the whole workspace for local views.
- Filter soft-deleted nodes in the query.
- Cap edges and nodes server-side; return truncation metadata so the UI can
  show "showing N of M connections".
- Render in canvas/WebGL; defer layout calculation off the main interaction
  path and cache layouts where feasible.
- Graph code is dynamically imported so capture and editor routes stay light.

## Accessibility

- Graph canvas has an accessible name and description.
- The connections/backlinks list is the keyboard-accessible equivalent and is
  available without opening the graph.
- Keyboard navigation can select nodes and open documents; focus order is
  deterministic.
- Node status and edge types are indicated by text and shape, not color alone.
- Contrast meets WCAG 2.2 AA on the canvas theme; test both themes.

## Testing

- Link extraction and graph query tests (including tenant isolation and
  soft-deleted rows).
- Deterministic adjacency API tests with seeded graphs.
- Performance check on a seeded workspace at the node limits.
- Accessibility test that every connected document is reachable through the
  list view without the canvas.
- End-to-end smoke test: create link, open local graph, click node, open
  document.

## Open decisions

- AI relation extraction scope and storage/retention (not in Phase 4).
- Whether tag, attachment or same-space edges are added later as optional
  toggleable layers (not in Phase 4).
