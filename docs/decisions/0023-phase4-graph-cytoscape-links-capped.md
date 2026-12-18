# 0023 — Phase 4 graph: Cytoscape.js, internal links only, local plus capped workspace graph

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Phase 4 adds the knowledge graph view ([graph.md](../graph.md)). Open question
Q6 asked which rendering library to use; the graph design also left the
workspace-wide view and edge types open. The graph must stay an exploration
aid with an accessible list alternative and must not become a dense,
distracting hairball (ADHD-friendly requirements).

## Options considered

1. **Library** — Cytoscape.js; react-force-graph (2D/3D).
2. **Edges** — internal document links only; links plus shared tags;
   links plus tags and same-space relationships.
3. **Scope** — local note neighborhood only; local graph plus a capped
   workspace graph; full uncapped workspace graph.

## Decision

- **Rendering library: Cytoscape.js.** It is used client-side, dynamically
  imported, with canvas rendering. Its layouts and graph algorithms are used
  for deterministic local and workspace views without a React peer-dependency
  risk. The accessible connections/backlinks list remains the keyboard-first
  equivalent; canvas navigation is not the only route to a document.
- **Edges: explicit internal links only.** Graph edges come from
  `document_links` (wiki links and mentions). Tag hub edges, attachment nodes,
  same-space edges and AI-extracted relations are not shown in the Phase 4
  graph. AI relation extraction remains off and is not part of this phase.
- **Views: local graph plus a capped workspace graph.** The local graph shows
  the open note's 1–2 hop neighborhood (depth 1 default, depth 2 selectable).
  The workspace graph shows a bounded overview (default cap 300 nodes) with
  filters; server responses include truncation metadata and bounded node/edge
  lists. Local view defaults to a hard node cap (150) with a clear message and
  list fallback when exceeded.
- Graph queries stay tenant-scoped, respect soft-deleted documents and return
  only node metadata (document ID, title, tags summary, degree), never content
  bodies. Motion respects `prefers-reduced-motion`; layouts do not animate
  continuously.

## Consequences

- The graph bundle is loaded only on graph routes/panels; capture and editor
  routes stay light.
- Existing backlinks endpoints and `document_links` remain the single source
  of truth; no new relation storage is required for Phase 4.
- Users who do not enable or open the graph still have the backlinks list;
  accessibility tests cover that list as the equivalent path.
- Adding tag/attachment/AI edges later is a new decision and must remain
  toggleable and separately stored where applicable.

## Verification

- Graph API tests for tenant isolation, soft-deleted filtering, caps,
  truncation metadata and 1/2-hop neighborhoods.
- Accessibility tests prove every connected document is reachable through
  the list view without the canvas, with keyboard selection and visible focus.
- Seeded workspace performance check at the node caps; reduced-motion test.
