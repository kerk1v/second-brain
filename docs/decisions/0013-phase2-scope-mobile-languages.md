# 0013 — Phase 2 scope, mobile, languages and offline boundary

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Phase 1 shipped the foundations. Phase 2 covers the editor, capture, Now view,
organization basics, attachments, search, PWA and accessibility baseline.
Several product choices affect most Phase 2 work: how much of the roadmap is
in scope, the mobile approach, UI languages, and how much offline capability
arrives now versus with Yjs in Phase 3.

Open questions: Q5, plus new decisions on scope, UI language and offline
scope.

## Options considered

1. **Scope** — full Phase 2 roadmap; trimmed MVP; or editor + capture first.
2. **Mobile** — PWA only; PWA + Capacitor wrapper now; Expo native app.
3. **Languages** — English only; English + Spanish from the start; Spanish
   first.
4. **Offline** — capture queue only; capture plus read-only cache; full
   offline editing now.

## Decision

- **Scope: full Phase 2 roadmap as written** in
  [roadmap.md](../roadmap.md): BlockNote editor with save states, versions
  and conflict handling; quick capture + Inbox; Now view + Focus Mode shell;
  spaces/tags basics; wiki links/backlinks extraction; attachments through
  Silo S3 with quotas and previews; PostgreSQL FTS search with snippets and
  filters; PWA shell with offline capture queue; accessibility baseline.
- **Mobile (Q5): PWA + Capacitor wrapper in Phase 2.** The PWA remains the
  source of truth; Capacitor packages the same web app for Android/iOS. Do
  not create a second native UI codebase (no Expo). Native capabilities are
  limited to wrapping, share target and app lifecycle needed for capture;
  push notifications are not part of Phase 2.
- **UI languages: English + Spanish from the start.** Add i18n scaffolding
  and ship both English and Spanish catalogs in Phase 2. Every shipped UI
  string has keys in both catalogs; missing translations are a defect.
- **Offline scope in Phase 2: quick capture queue only.** Capture works
  offline and queues visibly; opening or editing existing notes offline arrives
  with Yjs in Phase 3.

## Consequences

- Phase 2 is a large vertical slice; it will be delivered in coherent
  commits/chunks with tests first (editor, capture, search, attachments,
  organization, PWA/mobile, i18n, accessibility).
- Capacitor adds a mobile build/release pipeline and wrapper configuration
  but no second UI implementation.
- Every new UI feature must add English and Spanish strings; reviews check
  catalog completeness.
- Offline editing and conflict-free sync remain Phase 3; Phase 2 offline
  state is limited to the capture queue and explicit queued state.

## Verification

- Phase 2 exit criteria from the roadmap plus: Capacitor wrapper builds and
  launches the web app; both language catalogs complete for shipped strings;
  offline capture produces a visible queued state and syncs on reconnect.
