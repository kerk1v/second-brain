# 0034 — Four selectable workspace themes with Quiet Rail as the default

- Status: Accepted; implemented
- Date: 2026-12-20
- Deciders: repository owner (kerk1v)

## Context

Four ADHD-friendly layout mockups were built under `/mockups` (Quiet Rail,
Spotlight, Command Deck and Triage Desk) so the owner could compare workspace
arrangements. The owner asked to implement all four as real themes, make Quiet
Rail the default, and let each user choose another theme with the choice saved
(see [frontend.md](../frontend.md#layout-mockups-mockups)).

## Decision

- **Themes.** The four mockup directions are the four application themes with
  stable ids: `quiet-rail` (default), `spotlight`, `command-deck` and
  `triage-desk`. `lib/themes.ts` is the single source for ids, names,
  taglines/descriptions and the fallback `resolveTheme` (unknown values become
  Quiet Rail). Mockups and themes must keep the same id set (tested).
- **Persistence.** The chosen theme is stored per user per workspace in the
  existing `user_workspace_preferences.settings` JSONB as `theme` through the
  existing `GET`/`PUT /v1/workspaces/{tenant}/preferences` API (ADR 0019 for the
  preferences store). No migration is needed. Unknown theme values are
  rejected with 422. Another user in the same workspace keeps their own theme.
- **Applying the theme.** The workspace layout reads the user's preferences on
  the server (`getWorkspaceThemeServer`), falls back to Quiet Rail on error or
  unknown values, and passes `initialTheme` to `WorkspaceShell`. `ThemeProvider`
  applies `data-theme` to the shell wrapper and `document.documentElement`, and
  saves changes with an optimistic `PUT {theme}`. If the save fails the previous
  theme is restored and one dismissible `role="alert"` is shown by the provider.
  A compact **Theme** select appears in each shell; Settings → **Appearance**
  shows four cards with a wireframe preview, a Default badge on Quiet Rail and
  a Current marker; choices are disabled while saving.
- **Visual tokens.** Quiet Rail's warm palette is the root default; each
  `[data-theme]` block in `globals.css` overrides background, card, border,
  muted/accent and primary tokens. Triage Desk uses violet primary `#6d5bd0`;
  the other themes use blue `#1d4ed8`. Existing components using the CSS
  variables pick up the theme automatically.
- **Shells (all routes use the active theme's chrome unless Focus Mode is on):**
  - **Quiet Rail** — sticky left sidebar (large screens) with brand, workspace
    switcher, primary navigation, theme select, Focus mode, language and sign
    out; mobile top bar with workspace switcher, horizontal nav and controls;
    slim top bar with Quick Capture and notifications. The Now page shows the
    date and greeting, a “Right now” hero with up to three pinned notes
    (Continue writing, unpin), the capture card, “Pick up where you left off”
    with pin/unpin, and a daily rail with Today's scheduled reminders, a Focus
    mode card and Spaces. Main width `max-w-6xl`.
  - **Spotlight** — minimal header, centred `max-w-3xl` column, footer
    navigation row. The Now page is “One thing at a time”: the hero is the
    first pinned note (or most recent if none) with Resume writing, Switch
    note, pinned chips and a “Max three pinned” hint; then the capture card and
    up to three recent note cards with pin/unpin.
  - **Command Deck** — icon rail with labelled/titled navigation, command-bar
    link to Search (`/` hint), Quick Capture and controls. The Now page is a
    three-pane layout: Pinned (New note creates and opens a note, selecting a
    note shows it in the preview) and Recent list, a Preview pane loading the
    document detail plaintext plus Open note and pin/unpin, and a Command
    palette panel (Search `/`, Graph `G`, Focus `F`, Inbox, Settings) with
    Today's reminders. Bottom status dock shows offline/queued status and the
    shortcut hints.
  - **Triage Desk** — top bar with navigation, search, capture and controls.
    The Now page is a three-column board: Inbox (`scope=inbox` documents not
    pinned, Move to Doing pins the note), Doing now (pinned notes, count
    `n of 3`, dashed “Add another thing when you are ready” slot when between
    1 and 2, unpin action), Later (recent non-inbox, non-pinned notes, Move to
    Doing). Counts use words; there are no red counters or streaks. Move
    actions are disabled when three notes are pinned or the user is a viewer.
- **Focus Mode** hides the theme chrome in every theme and uses a minimal
  `max-w-3xl` frame with an exit Focus mode button.
- **Keyboard shortcuts** in the shell (ignored while typing in inputs,
  textareas, selects or contenteditable): `F` toggles Focus Mode, `G` opens
  Graph, `/` opens Search. Quick Capture keeps `Alt+C`.
- **Accessibility / i18n.** Navigation is links with `aria-current`, icon-only
  navigation in Command Deck has `aria-label` and `title`, selected notes use
  `aria-pressed`, errors use `role="alert"`, save/saving feedback uses
  `role="status"`, and Reduced Motion CSS is unchanged. All new labels exist in
  English and Spanish.
- **Mockups gallery.** `/mockups` remains a static sample-data gallery; its
  `sb_mockup_choice` cookie only records the gallery selection. The live theme
  is the saved preference described above.

## Consequences

- Every user can switch among the four layouts without changing data; Quiet
  Rail is shown for new users and whenever preferences cannot be read.
- The choice follows the user across browsers/devices in the same workspace
  because it is stored server-side; per-workspace preferences mean a different
  workspace can keep a different theme.
- Existing pages (Notes, Inbox, Search, Graph, editor, Trash, Settings) inherit
  the theme palette and shell chrome; their interiors are unchanged.
- The Now dashboard is implemented per theme against real APIs (`/now`,
  `/documents?scope=inbox`, `/documents/{id}`, `/reminders`, `/spaces`); the
  mockup timer and drag-and-drop on Triage Desk are not implemented — moving
  between columns uses pin/unpin, and Focus Mode is the only timer-like aid.
- Tests: backend 119, web 91 (new themes, picker, shell and dashboard tests).

## Verification

- Backend preferences tests: default `theme` is `quiet-rail`, partial update
  saves and persists, another user keeps their theme, unknown theme returns 422
  without changing the saved value.
- Web tests: theme metadata and fallbacks match mockups and both languages;
  ThemePicker/ThemeSelect save through preferences, set `data-theme`, show
  saved state and revert with an alert on failure; WorkspaceShell renders each
  shell, persists a select change with the live layout switching, keeps Quiet
  Rail when saving fails, handles `F`/`G`/`/` shortcuts and hides Trash from
  viewers; NowView dashboards test Quiet Rail (inbox/recent/daily rail and
  viewer read-only), Spotlight (hero, resume, pin), Command Deck (preview,
  switching note, new note), and Triage Desk (columns, counts, Move to Doing,
  new note).
- Live check on `secondbrain-test`: after deploy, set theme via preferences,
  reload and confirm the page renders that shell and `data-theme`.
