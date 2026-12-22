# ADHD-friendly design

**Status:** product and UX principles; the Phase 1–6 UI implements the capture, Now/Focus, themes, quiet hours, onboarding and help principles described here (ADRs 0033–0046).

Second Brain is designed for people with ADHD and for anyone who benefits from
lower friction and less cognitive load. ADHD is not one profile: every
mechanism below is configurable or removable, and defaults favor calm and low
effort. This document defines product requirements, not medical advice.

## Core principles and required behaviors

### 1. Capture before organizing

- **Global quick capture** from anywhere in the app with one keyboard shortcut
  and from the PWA share target or home-screen shortcut.
- Capture opens a single plain-text field. No folder, tag, format, title or
  category is required. A title is derived from the first line if the user
  does not supply one.
- New captures land in the **Inbox**. The user can move or triage them later;
  nothing forces immediate decisions.
- The editor opens and accepts text before the server confirms the save. The
  client persists locally first and shows an explicit state: `saving`,
  `saved`, `queued offline`, `failed — retry`.
- "Save and close" is never required to keep content. Navigating away or
  closing the tab must not lose an edit.

### 2. One thing at a time

- A **Now** view shows a small user-pinned set (default maximum 3) of active
  notes, not a feed of everything.
- **Focus Mode** hides navigation, badges and non-essential chrome, expands
  the editor, and suppresses in-app interruptions.
- An optional single-task timer belongs to the current note. It is never
  required, never starts automatically, and can be paused or closed without
  nagging.

### 3. Externalize working memory

- Autosave with a visible, non-animated status indicator and a "last saved"
  time.
- **Resume where you left off:** the home screen offers recent documents and
  the last position in the current note.
- Breadcrumbs, recent edits, a visible trash with restore, and undo for
  destructive actions.
- Long documents can be summarized on demand (AI, opt-in) and folded into a
  short outline; the user controls what is shown.

### 4. Low decision load

- One obvious primary action per screen (capture on home, search everywhere,
  edit in focus).
- A command palette with plain-language commands, plus visible keyboard
  shortcuts for every primary action.
- Progressive disclosure: advanced settings and integrations live in
  Settings, not beside the writing surface.
- Sane defaults over configuration. Templates are optional starting points,
  never mandatory steps.
- Empty states explain the next single step with one button, not a wall of
  onboarding.

### 5. Gentle time and task support

- Reminders are created only by the user, with explicit date/time and
  timezone. They can be snoozed, dismissed silently, or edited.
- **Quiet hours** default to **22:00–08:00 in the user's local timezone**,
  editable or removable per user (ADR
  [0019](decisions/0019-notifications-quiet-hours.md)); plus a per-workspace
  notification toggle. No notifications during focus sessions unless the user
  opts in. Phase 2 delivers in-app notifications only; email/push are later.
- Optional task checkboxes and simple due dates inside documents. Overdue
  items are shown neutrally, never in red shaming counters.
- A "pick up where you left off" card summarizes recent activity the user
  chooses to show, without exposing content on lock screens.
- Breaking a long note into next steps can be suggested by AI, shown as a
  preview the user accepts or ignores.

### 6. Calm, legible interface

- Restrained default palette with high contrast; status never conveyed by
  color alone (icons and text accompany it).
- `prefers-reduced-motion` respected, plus an explicit setting to disable
  non-essential motion; animations are short and functional.
- Adjustable text size and density; optional dyslexia-friendly font choice.
- No flashing, autoplay, parallax, countdown pressure or pull-to-refresh
  surprises.
- Navigation stays in the same place; labels use plain words.

### 7. No guilt or attention capture

Prohibited patterns:

- Streaks, "you broke your streak", guilt copy, or gamified loss framing.
- Red badge counts for non-urgent items; badges only for actionable,
  user-requested events.
- Infinite scroll as the default feed.
- Surprise notifications, fake urgency, or re-engagement nags after
  inactivity.
- Confirmation dialogs that shame the user or make cancellation hard.
- Hiding export or account deletion.

### 8. Optional body doubling

An opt-in focus session can show that another consenting workspace member is
also in a focus session, with a shared timer. It requires no camera or screen
sharing, and presence is visible only inside the workspace.

### 9. AI with the user in control

- AI is bring-your-own and optional (ADR
  [0005](decisions/0005-byo-ai-usage-ledger.md)): the project supplies no
  models or provider keys. With no provider configured, editing and FTS
  search work normally and AI controls are absent or clearly inactive.
- Workspaces or users configure common providers (OpenAI, Anthropic,
  DeepSeek, ...); model and reasoning effort are selectable when supported.
- AI features are opt-in and explicitly triggered, never automatic on
  capture, save, search or idle time. Background AI (such as semantic
  indexing) requires a separate explicit workspace opt-in.
- AI never edits, deletes, sends or schedules anything without an explicit
  user action. Suggestions appear as previews with accept/reject.
- Inline suggestions are dismissible with one key; they never steal focus or
  change text under the cursor.
- Usage is visible and calm: tokens and estimated cost are tallied per
  user/workspace, with optional budgets; over-budget states are clear
  errors, not nagging notifications.

## Accessibility baseline

The UI must meet **WCAG 2.2 AA** and follow cognitive accessibility guidance
(for example the W3C COGA guidance) where applicable:

- Full keyboard operation, visible focus, logical focus order, no keyboard
  traps.
- Focus management in modals, command palette, slash menu and capture dialog
  (Radix primitives help; verify behavior in tests).
- Text contrast at AA, non-text contrast, and reflow at 200% zoom / 320 CSS px
  width without loss of function.
- Target size at least 24x24 CSS px (44x44 where practical on touch).
- Screen reader names and roles for editor toolbar, save state (`aria-live`
  polite), search results and graph alternatives.
- Reduced motion honored; no flashing content.
- Errors are described in plain language with a recovery action; timeouts warn
  and allow extension.
- Status is never color-only.
- The knowledge graph has a keyboard-accessible list/table alternative; it is
  never the only way to reach a document.

## Performance targets (proposed)

Verify these with automated measurements in implementation; adjust with
evidence.

| Interaction | Target |
| --- | --- |
| Quick capture input ready | under 100 ms after shortcut locally |
| First keystroke persisted locally | immediate (IndexedDB write started) |
| Saved/queued state visible | under 500 ms after edit pause |
| Editor typing | no dropped keystrokes; smooth at 60 fps on a mid-range laptop |
| Search first results (Postgres FTS) | p95 under 300 ms server time for a typical workspace |
| Offline capture | accepted immediately, queued visibly, synced on reconnect |
| Graph local view | interactive under 2 s for 150 nodes |

## Measurement and research

- Usability sessions with participants who have ADHD, covering capture,
  returning to work, triage and notification settings.
- Track success rate and time-to-capture in moderated tests; never record
  note content.
- Any product analytics are opt-in or aggregate only, documented in the
  privacy policy, and excluded from AI training.
- Accessibility audits: automated (axe) in CI plus manual keyboard and screen
  reader checks per release.

## Acceptance checklist for user-facing changes

- [ ] Works keyboard-only; focus visible and restored after dialogs.
- [ ] Save, offline, error and retry states are explicit and tested.
- [ ] Reduced motion and contrast requirements met.
- [ ] No guilt, urgency or attention-capture patterns added.
- [ ] Empty and error states give one clear next action.
- [ ] Capture path stayed one field and zero required metadata.
- [ ] AI output is previewed and requires explicit acceptance for any change.
- [ ] AI actions are explicit, use configured BYO credentials, and show which
      provider/model will receive text; no project AI keys or automatic calls.
- [ ] Performance budgets measured where the change affects them.
