# 0035 — Graph view: declutter visuals, calmer layouts and canvas controls

- Status: Accepted; implemented
- Date: 2026-12-20
- Deciders: repository owner (kerk1v)

## Context

The Cytoscape graph at `/app/{workspace}/graph` was hard to read: every node
showed its full label at all times, nodes were a uniform small grey size,
edges were thin monochrome arrows, the canvas was only 320 px tall, and dense
views (the capped workspace graph, up to 300 nodes) used a force layout or a
plain grid where labels overlapped and isolated notes added noise. The owner
reported the graph was too cluttered.

## Decision

- **Labels by exception.** Labels are shown for all nodes only when the canvas
  has at most 14 nodes. In larger graphs the root note (local scope), the eight
  highest-degree linked notes, hovered nodes and all nodes labelled through the
  **Show all labels** toggle are labelled. Cytoscape also hides labels when the
  effective font size drops below 8 px (`min-zoomed-font-size`). Labels wrap at
  120 px and use a soft card-coloured background pad for contrast.
- **Node and edge visual hierarchy.**
  - Note nodes scale with degree via `mapData(degree, 0, 8, 18, 40)`, use the
    theme primary colour with a card-coloured halo, and the root note in local
    scope is larger (46 px) with a thick focus ring and is always labelled.
  - Ghost nodes are smaller (16 px), card-coloured, dashed and italic in the
    muted colour.
  - Edges are curved bezier arrows at 45% opacity and 1.2 px; a hovered note
    highlights its closed neighbourhood at full opacity with thicker primary
    edges and dims the rest of the graph to 15% opacity. Hover also reveals that
    node's label and ring.
  - Colours are read from the active theme's CSS variables (primary, card,
    foreground, muted, border, ring) with safe defaults, and the graph re-inits
    when the theme changes.
- **Calmer layouts.** All layouts run without animation (`animate: false`), fit
  with padding and use larger spacing. Graphs of up to 48 visible nodes use
  `cose` with stronger repulsion (9000), 110 px ideal edge length, component
  spacing 80 and overlap avoidance. Denser graphs use `concentric` ordered by
  degree so hubs sit in the centre and leaves form outer rings.
- **Workspace overview filtering.** In workspace scope, notes with no links
  (`degree = 0`) are hidden from the canvas by default because they add visual
  noise but no relationships; a **Show unlinked notes** toggle (`aria-pressed`)
  brings them back. The toggle does not exist in local scope. Hidden counts are
  announced in a status line, and if every note in the view is unlinked a
  message replaces the empty canvas. The accessible connections list always
  includes every node and edge regardless of canvas filters.
- **Canvas and controls.** The canvas is taller (`h-[32rem]`, 320 px minimum,
  75vh maximum, `rounded-xl`) and sits under a toolbar with a visual legend
  (filled dot = note, dashed ring = missing note), **Show all labels**,
  **Show unlinked notes** (workspace only) and **Zoom in**, **Zoom out** and
  **Fit view** buttons. Zoom is clamped to 0.2–2.5 (1.25x per step) and wheel
  sensitivity is reduced to 0.25.
- **Unchanged behaviour.** Node tap on a document still opens the note; ghost
  taps do nothing; the accessible list, truncation notice, scope/document/depth
  selectors, backend caps (150 local / 300 workspace) and tenant scoping are
  unchanged. No backend or data-model change.

## Consequences

- Local graphs read as a small, clearly rooted map; large workspace graphs show
  hub labels only until the user asks for all labels, and unlinked notes no
  longer clutter the canvas.
- Hovering temporarily hides unrelated nodes/edges; moving away restores the
  view. Keyboard users keep the full connections list as the equivalent.
- Images and screenshots in docs are not produced; verification is by tests and
  live rendering on `secondbrain-test`.
- Tests: web 97 (graph tests 7: accessible list/scope/tap, canvas size and
  style, label threshold and Show all labels, concentric layout for dense
  graphs, unlinked-note toggle, zoom/fit controls, hover highlight/clear).

## Verification

- New graph tests were written first and failed before the implementation.
- `pnpm exec tsc --noEmit`, `pnpm exec eslint .`, `pnpm exec vitest run`
  (23 files, 97 tests) and `pnpm build` pass.
- Live check on `secondbrain-test` after deploy: graph page renders the taller
  canvas and toolbar; labels are limited on a large workspace graph and the
  toggles/zoom buttons are present.
