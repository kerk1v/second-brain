# Frontend

**Status:** implemented in `apps/web/` (Next.js App Router, TypeScript, Tailwind/shadcn, TanStack Query, TipTap editor, graph, search, realtime, settings, legal and operator pages) and deployed to the test cluster. Sections labelled planned describe early design.

## Stack

- **Next.js** (App Router) with **TypeScript** in strict mode.
- **shadcn/ui** components on **Radix UI** primitives, styled with **Tailwind
  CSS**.
- **TipTap 3 (ProseMirror)** for the document editor (ADR
  [0031](decisions/0031-editor-tiptap-images-v2.md)), with an inline
  attachment-backed image node.
- Generated TypeScript API client from the Python OpenAPI schema.
- PWA capabilities (manifest, service worker, IndexedDB offline queue) from
  the first release; Capacitor wrapper considered later.

## Responsibilities

The web app owns rendering, client-side interaction, local persistence for
offline/optimistic behavior, and the local session cookie. It does **not** own
business rules, authorization, search logic or database access.

- Server Components fetch from the Python API using the user's session.
- Route handlers under `app/api/` act as a thin BFF: they forward the
  authenticated session as a short-lived audience-scoped JWT and stream AI
  responses via the Vercel AI SDK. AI is bring-your-own: provider credentials
  belong to the user/tenant, are stored encrypted server-side, and are never
  sent to the browser.
- The browser never receives service credentials for S3, Postgres, the search
  engine, the job system, realtime providers or AI providers. It receives
  scoped realtime tokens and permitted AI model choices/capabilities from the
  API. Attachment bytes go through the BFF/API, never to the bucket directly.

## Planned structure

```text
apps/web/
  app/
    (auth)/sign-in/...
    (app)/[workspace]/
      now/                 home: pinned items, resume, capture entry
      inbox/               triage list
      doc/[id]/            editor route
      search/              search results
      graph/               knowledge graph
      settings/            workspace, members, AI providers & usage, ADHD/accessibility prefs
    api/                   BFF route handlers (proxy, AI streaming)
  components/              UI components (shadcn/ui based)
  features/                capture, editor, search, graph, settings
  lib/
    api-client/            generated client + fetch wrapper
    auth/                  local session helpers
    offline/               IndexedDB queue, sync
    realtime/              Yjs provider setup
    telemetry/             OpenTelemetry browser instrumentation
  public/
  tests/
```

Route names are indicative; final information architecture will be validated
in usability tests. Whatever the routes, capture, search and "resume" must be
reachable from every screen.

## Data fetching and state

- Server Components load initial page data; client components handle
  interaction.
- Mutations send requests through the typed API client, with optimistic UI
  where safe and explicit rollback on failure.
- A client cache/state library is not yet chosen; if one is added it must
  support optimistic updates, offline persistence and tenant-scoped keys.
  Record the choice in an ADR.
- Every cache key and local store record includes the active tenant ID and
  user ID so switching workspaces never displays the previous workspace's
  data.
- On workspace switch, client caches and local drafts for the previous
  workspace are cleared or partitioned, never merged.

## Auth and workspace switching

- The app provides its own sign-in, registration, password recovery and
  membership UI backed by local accounts.
- The active workspace comes from the session, validated server-side by the
  Python API on every request. The UI displays the active workspace name
  persistently and makes switching explicit.
- On membership removal or session expiry, in-flight requests fail closed and
  the UI shows a sign-in or access message without leaking cached content.

## UI system

- shadcn/ui components are copied into the repo and customized through design
  tokens; Radix primitives provide accessible behavior (dialogs, menus,
  focus management).
- Tokens cover color, spacing, radius, typography, density and motion.
  Themes must pass contrast checks; high-contrast and reduced-motion modes
  are settings as well as media-query aware.
- A keyboard shortcut registry owns shortcuts, displays them in the command
  palette, and avoids conflicts across editor, capture and dialogs.
- The editor and graph are dynamically imported (client-only) to keep the
  capture and read paths light.

## Offline and PWA

- Service worker caches the app shell and static assets; data caching is
  explicit and tenant-scoped.
- **Offline scope in Phase 2 (ADR
  [0013](decisions/0013-phase2-scope-mobile-languages.md)):** quick capture
  works offline and shows a visible queue state. Opening or editing existing
  notes offline arrives with Yjs in Phase 3.
- Web Share Target and app shortcuts let mobile users capture from the OS
  share sheet and home screen once the PWA is installed.
- Push notifications (if added later) are opt-in, respect quiet hours and
  never contain note content by default.

## Mobile strategy

**Decided (ADR [0013](decisions/0013-phase2-scope-mobile-languages.md)):**

1. **PWA first, then Capacitor in Phase 2.** Installable PWA with offline
   capture queue, share target, responsive layout. Capacitor wraps the same
   web app for Android/iOS in Phase 2; it does not fork the UI.
2. **No Expo / React Native app.** A second native UI codebase is not
   justified now.
3. Native capabilities are limited to wrapping, share target and app
   lifecycle needed for capture; push notifications are not part of Phase 2.

## Languages

Phase 2 ships **English and Spanish** (ADR
[0013](decisions/0013-phase2-scope-mobile-languages.md)): add i18n
scaffolding and keep both catalogs complete for every shipped UI string.
Missing translations are a defect; strings without translation are not
shipped.

## AI settings UI (bring-your-own)

- **Workspace AI settings (owner/admin):** enable/disable AI, configure tenant
  shared provider credentials (OpenAI, Anthropic, DeepSeek, ...), set
  defaults for provider/model/reasoning, choose whether members may add
  personal credentials, set usage budgets/limits, and view workspace usage
  and estimated cost.
- **Personal AI settings (each user):** add personal provider credentials
  (hidden from tenant admins), verify them, choose default model and
  reasoning effort when supported, set a personal budget, and view own
  usage/cost. If the workspace disables AI, these controls are inactive.
- Provider fields are write-only after creation (show a masked hint only).
  Model and reasoning dropdowns populate from provider capabilities once a
  credential is configured and verified.
- Usage views show requests, tokens (input/output/cached/reasoning),
  estimated cost and period filters, clearly labelled as estimates billed to
  the credential owner's provider account. No note/prompt content is shown
  in usage views.
- Empty/disabled states explain that AI is optional and that FTS search and
  editing work without a provider; one clear action to configure one.

## Error, loading and empty states

- Skeletons for route loading; no layout jumps that move the editor.
- Offline bar and queued-change indicators are quiet and persistent, never
  modal.
- API errors map to plain-language messages with a retry action and a
  request ID; never raw stack traces or SQL.
- Empty states give one clear next action.
- Destructive actions require confirmation when irreversible, are undoable
  where possible, and never use shame copy.

## Accessibility implementation

- Semantic landmarks and headings; landmarks stable across routes.
- Focus moved to dialog content on open and restored to the trigger on close.
- `aria-live="polite"` for save/queue status; assertive only for blocking
  errors.
- Graph has a list/table alternative and keyboard navigation to documents.
- Automated axe checks in component tests and end-to-end tests; manual
  keyboard and screen-reader pass per release.
- See [adhd-friendly.md](adhd-friendly.md) for the full requirements.

## Observability

- Browser OpenTelemetry instrumentation reports page loads, API timings,
  editor save failures and offline queue depth as metrics and traces.
- Never attach note text, search queries containing content or prompts to
  telemetry. See [observability.md](observability.md).

## Testing

Unit and component tests with Vitest and Testing Library, end-to-end with
Playwright, accessibility and keyboard flows included; see
[testing.md](testing.md). Tests are written first per
[AGENTS.md](../AGENTS.md).

## Open decisions

- Realtime provider client library (Liveblocks vs PartyKit/Yjs).
- AI orchestration split between Next.js route handlers and the Python API.
- Provider registry expansion/custom endpoints and price catalog maintenance.
- i18n library choice and translation catalog format (implementation detail
  for Phase 2).

## Layout themes and mockups (`/mockups`)

The four ADHD-friendly layout directions are implemented as selectable themes
(ADR [0034](decisions/0034-four-themes-quiet-rail-default.md)):

- **Quiet Rail** (default) — sticky left sidebar, focused `max-w-6xl` main
  column and, on Now, a quiet daily rail (Today reminders, Focus card, Spaces).
  Now shows the date and greeting, a “Right now” pinned hero (max 3), capture,
  and “Pick up where you left off” with pin/unpin.
- **Spotlight** — minimal chrome, single centred `max-w-3xl` column, footer
  navigation. Now shows “One thing at a time” (first pinned note or latest
  recent, Resume writing, Switch note, pinned chips + “Max three pinned”),
  capture and recent cards.
- **Command Deck** — icon rail, command-bar link to Search, pinned/recent list
  pane, preview pane (loads document plaintext), command palette panel (Search
  `/`, Graph `G`, Focus `F`, Inbox, Settings) with Today reminders, and a status
  dock with shortcut hints.
- **Triage Desk** — three soft columns: Inbox (`scope=inbox`, Move to Doing
  pins a note), Doing now (pinned notes, `n of 3`, dashed add slot, unpin), and
  Later (recent non-inbox notes, Move to Doing). No red counters or streaks.

**Choosing and saving a theme.** Settings → **Appearance** shows four cards
with wireframe previews; each shell also has a compact Theme select. The choice
is saved per user per workspace with
`PUT /v1/workspaces/{tenant}/preferences {theme}` in
`user_workspace_preferences.settings.theme` (default `quiet-rail`, unknown
values rejected with 422). The workspace layout reads the saved theme on the
server and falls back to Quiet Rail if it cannot. A failed save reverts the
theme and shows a dismissible alert; the controls are disabled while saving.
Theme palettes are CSS variables per `[data-theme]`; Triage Desk uses violet
`#6d5bd0`. Focus Mode hides theme chrome in every theme and keeps a centred
`max-w-3xl` frame. Shell shortcuts (ignored while typing): `F` Focus Mode, `G`
Graph, `/` Search; Quick Capture keeps `Alt+C`.

Shared ADHD-friendly rules in all four: one primary action per view, pinned
working set capped at three notes, status with icon plus text (no red counters
or streaks), capture without required metadata, Focus Mode one action away,
reduced-motion respected, optional quiet reminders.

The static design gallery remains under `/mockups` (public test route, sample
data only): `/mockups` plus `/mockups/quiet-rail`, `/mockups/spotlight`,
`/mockups/command-deck` and `/mockups/triage-desk`. Its “Choose this layout”
button stores only the gallery cookie `sb_mockup_choice`; it does not change
the live theme (use Settings → Appearance or the shell Theme select).
