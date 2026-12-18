# Frontend

**Status:** Phase 1 shell lives in `apps/web/` (Next.js App Router, dev/Clerk sign-in, workspace switching, notes CRUD, TanStack Query). Later-phase sections remain proposed.

## Stack

- **Next.js** (App Router) with **TypeScript** in strict mode.
- **shadcn/ui** components on **Radix UI** primitives, styled with **Tailwind
  CSS**.
- **BlockNote** for the document editor.
- Generated TypeScript API client from the Python OpenAPI schema.
- PWA capabilities (manifest, service worker, IndexedDB offline queue) from
  the first release; Capacitor wrapper considered later.

## Responsibilities

The web app owns rendering, client-side interaction, local persistence for
offline/optimistic behavior, and the Clerk session. It does **not** own
business rules, authorization, search logic or database access.

- Server Components fetch from the Python API using the user's session.
- Route handlers under `app/api/` act as a thin BFF: they forward the
  authenticated session as a short-lived audience-scoped JWT and stream AI
  responses via the Vercel AI SDK. AI is bring-your-own: provider credentials
  belong to the user/tenant, are stored encrypted server-side, and are never
  sent to the browser.
- The browser never receives service credentials for S3, Postgres, the search
  engine, the job system, realtime providers or AI providers. It receives
  short-lived presigned URLs, scoped realtime tokens and permitted AI model
  choices/capabilities from the API.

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
    auth/                  Clerk helpers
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

- Clerk provides sign-in, session and organization membership UI.
- The active workspace comes from the Clerk session, validated server-side by
  the Python API on every request. The UI displays the active workspace name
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
- Notes opened recently are available read-only offline; editing offline
  uses local persistence and queues changes for sync (see [realtime.md](realtime.md)
  and [editor.md](editor.md)).
- Quick capture works offline and shows a visible queue state.
- Web Share Target and app shortcuts let mobile users capture from the OS
  share sheet and home screen once the PWA is installed.
- Push notifications (if added later) are opt-in, respect quiet hours and
  never contain note content by default.

## Mobile strategy

Proposed path:

1. **PWA first.** Installable, offline capture, share target, responsive
   layout. One codebase, fastest feedback.
2. **Capacitor wrapper later** if native capabilities are needed (native share
   extensions, better background sync, filesystem, reliable notifications).
   The wrapper embeds the web app; it does not fork the UI.
3. **Expo / React Native** only if a native-only experience is justified and
   the cost of a second UI codebase is accepted. This is an open decision.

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

- Client cache/state library.
- Mobile: PWA + Capacitor vs Expo.
- Realtime provider client library (Liveblocks vs PartyKit/Yjs).
- AI orchestration split between Next.js route handlers and the Python API.
- Provider registry expansion/custom endpoints and price catalog maintenance.
