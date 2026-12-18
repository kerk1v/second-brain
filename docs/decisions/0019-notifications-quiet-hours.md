# 0019 — Notifications: in-app only and default quiet hours

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Phase 2 adds reminders and ADHD-friendly gentle time support. Open questions
Q16 (email/push providers) and Q25 (notification channels and quiet-hours
defaults).

## Options considered

1. In-app only in Phase 2 with quiet hours default 22:00–08:00 local.
2. In-app only with no default quiet hours.
3. In-app + email now (provider separately).
4. In-app + email + push now.

## Decision

- **Channels in Phase 2: in-app only.** Reminders and notifications appear
  inside the app. No email or web-push delivery in Phase 2; provider choice
  (Q16) is deferred to the phase that adds external delivery.
- **Quiet hours default: 22:00–08:00 in the user's local timezone**, editable
  or removable per user. During quiet hours, in-app notifications are deferred
  or delivered silently according to the user's preference; they never use
  sound/urgent styling by default.
- Per-workspace notification toggle remains; reminders are created only by
  the user with explicit time and timezone and can be snoozed/dismissed
  silently.
- No notification contains note content in external channels (not applicable
  yet; in-app notifications link to the note without embedding sensitive text
  in OS-level notifications if a wrapper is added later).

## Consequences

- Reminder delivery workflows (Temporal timers) need only write in-app
  notification/reminder state in Phase 2.
- User preferences gain quiet-hours settings with default 22:00–08:00 local.
- Email/push providers and delivery infrastructure remain open for a later
  phase (Q16 stays open for future delivery, but Phase 2 channel decision is
  settled).

## Verification

- Tests cover quiet-hours default, per-user override, deferral/silent
  behavior, reminder creation/snooze/dismiss and role restrictions (viewers
  cannot create reminders).
