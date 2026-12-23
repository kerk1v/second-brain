# 0042 — Launch polish: ten languages, legal pages and cookie consent, break-glass, support inbox, onboarding and inline help

- Status: Accepted; implemented
- Date: 2026-12-21
- Deciders: repository owner (kerk1v)

## Context

The owner reviewed the pre-launch product and asked for:
- a review of untranslated text (plan descriptions and other info texts);
- German, French, Italian, Portuguese, Dutch, Ukrainian, Polish and Russian
  translations in addition to English and Spanish;
- terms (with disclaimer), legal notice (operator, responsible person, source
  code), privacy policy, subprocessor list and GDPR cookie consent in all
  languages;
- break-glass access for support and abuse handling;
- a support message page whose messages are visible and answered from a
  sub-page of the admin console;
- first-run onboarding polish;
- multilingual hover help on fields and elements.

## Decisions

### Languages (10 locales)

- Supported locales are `en`, `es`, `de`, `fr`, `it`, `pt`, `nl`, `uk`, `pl`,
  `ru`. Every locale has a complete message catalogue with the same keys as
  English (enforced by a test); `translate()` still falls back to English if a
  key is missing at runtime.
- The language can be changed anywhere from a language selector: app header,
  Settings, sign-in/sign-up/password pages, legal pages and the admin console.
  The choice is stored in `localStorage` (`sb_locale`) and applied to
  `<html lang>`.
- Plan names and descriptions shown to customers are translated through
  `plan.<id>.label` / `plan.<id>.description` keys for the built-in plans
  (Free, Pro, Team); custom operator-created plans fall back to the
  operator-provided (untranslated) text. Hardcoded English strings in the
  invitation page, operator-only notice and legacy sign-in placeholders are
  moved into the catalogues. The static `/mockups` design gallery stays
  English (design reference, not product UI).
- Ukrainian is treated as a separate locale from Russian and its catalogue is
  written in Ukrainian.

### Legal pages and cookie consent

- New public pages under `/legal`: index, `/legal/imprint` (operator, person
  responsible, contact, source code and licence), `/legal/terms` (terms of use
  with a clear "no warranty / not professional advice" disclaimer),
  `/legal/privacy` (what is stored, who can see it, exporting and deleting
  data, AI and third-party processing, data subject rights), `/legal/cookies`
  and `/legal/subprocessors` (mail server/SMTP, Stripe for payments when
  enabled, hosting provider and the AI providers the user chooses). All
  documents are translated into the ten locales and interpolate operator
  details from one config module (`src/lib/legal.ts`): operator and person
  responsible Volker Kerkhoff, contact `volker@kerkhoff.es`, source code
  `https://github.com/kerk1v/second-brain`, licence MIT. No postal address is
  invented; the imprint states the address is available on request via the
  contact email until a full postal address is published.
- **Cookie consent banner** (GDPR): shown until a decision is stored in
  `localStorage` (`sb_cookie_consent_v1`). It explains that only strictly
  necessary storage is used (session cookie, local preferences such as
  language/theme/consent, offline drafts) and that no analytics, advertising
  or tracking cookies exist; the user can "Accept necessary only" or "Accept
  all" (both record the same strictly-necessary scope plus the consent
  timestamp), and reopen the banner from "Cookie settings" links in the footer
  and Settings. Consent records are per browser.
- A shared legal footer (imprint, terms, privacy, cookies, subprocessors,
  support, source code) appears on the auth pages, legal pages, support page
  and Settings.

### Break-glass access (support and abuse)

> Updated by ADR [0054](0054-admin-workspaces-page-and-user-break-glass.md):
> grants now target a user instead of a workspace (`user_id`, migration
> `0020_break_glass_user_target`) and cover documents authored by that user or
> in workspaces they own; the rest of this section describes the original
> workspace-targeted implementation.

- Migration `0012_phase6_support`: `break_glass_grants` (id, tenant_id,
  operator_user_id, reason, created_at, expires_at, revoked_at,
  last_used_at). Operators create a grant (reason ≥ 10 characters, duration
  5–240 minutes, default 60) from `/admin`; the grant can be revoked early.
  Every grant, revocation and content read is written to `audit_events`
  (`operator.break_glass_granted`, `operator.break_glass_revoked`,
  `operator.break_glass_read`).
- While a grant is active (not expired, not revoked, owned by the requesting
  operator), `GET /v1/admin/break-glass/{id}/documents` lists the workspace's
  live notes and `GET /v1/admin/break-glass/{id}/documents/{document_id}`
  returns a single note's title, plaintext and content, read-only. Access is
  limited to the tenant of the grant and the read updates `last_used_at`.
  The admin console shows active grants and opens a read-only viewer at
  `/admin/break-glass/{id}`. No ordinary operator endpoint exposes note
  content.

### Support inbox

- Migration `0012_phase6_support` also adds `support_tickets` and
  `support_messages` (tenant-scoped, RLS, operator policies). Members and
  above can open a ticket with a subject and message from
  `/app/{workspace}/support`, see their own tickets and replies, and add
  replies. Operators get `/admin/support` (`GET/POST /v1/admin/support/...`)
  listing all tickets across workspaces with status filter, reading the
  thread, replying (marks the ticket `answered`) and closing it. Replies from
  support are visible to the ticket owner in their support page. Creating,
  replying and closing events are audited (`support.ticket_created`,
  `support.ticket_replied`, `support.ticket_closed`).

### First-run onboarding

- `GET /v1/workspaces/{tenant}/onboarding` returns progress signals
  (`has_document`, `has_pinned`, `member_count`, `ai_configured`) plus the
  per-user `onboarding_dismissed` flag stored in the existing preferences
  JSONB (`user_workspace_preferences.settings`). The Now page shows a calm
  onboarding card for new workspaces with concrete steps: write or capture the
  first note, pin up to three notes to Now, try search and the graph, invite a
  teammate (done when the workspace has more than one member). Steps show a
  check when their real state is complete and link to the relevant action;
  "Dismiss" stores the preference permanently. No modal, no blocking wizard.

### Inline help

- A reusable `Help` component renders a clearly visible question mark in a
  circle (lucide `CircleHelp` inside a bordered round button) that shows a
  tooltip on hover and focus (`role="tooltip"`, `aria-describedby`), with text
  from the `help.*` message keys in the active language; all `help.*` strings
  are translated into the ten locales. The tooltip is rendered in a portal on
  `document.body` with fixed positioning so card/overflow containers never
  clip it, closes on Escape or outside pointer-down, and follows scroll and
  resize.
- Help icons appear next to the fields and controls where guidance helps:
  workspace switcher, search, spaces and tags, editor space/tags/pin, version
  history, attachments, backlinks, reminders and notifications; quiet hours,
  timezone, language, appearance/theme; semantic search, reranking, personal
  credentials, assisting enablement, budgets and the soft warning threshold;
  AI provider/model/reasoning and the assistant question box; assistant
  defaults and opt-out; graph scope/depth, label and unlinked-note toggles;
  Now pin limit; member invitation and roles; plan and billing; quick capture;
  trash; admin plans and audit log; break-glass and support pages.

## Consequences

- Ten complete catalogues must be maintained together; the i18n test fails if
  any locale misses a key or leaves a string empty. New UI strings added later
  must be added to all ten catalogues.
- Legal texts are a good-faith technical draft describing the actual system
  behaviour (self-hosted Postgres/Silo, mailcow SMTP, Stripe when enabled, no
  analytics, user-selected AI providers); the owner should have them reviewed
  before public launch, and publishing a postal address requires editing
  `src/lib/legal.ts` only.
- Break-glass and support data are tenant-scoped with forced RLS plus explicit
  operator policies; operator actions remain fully audited.
- The cookie banner records consent in the browser; there is no server-side
  consent ledger (no non-essential cookies exist to enable).

## Verification

- Backend tests cover onboarding progress and dismissal, break-glass
  grant/expiry/revocation/read isolation and audit rows, support ticket
  creation/reply/close, admin support listing via operator, RLS/tenant
  isolation for the new tables, and schema guard (revision
  `0012_phase6_support`).
- Web tests cover ten-locale catalogue parity and interpolation, language
  selector, translated plan names/descriptions, legal pages and cookie consent
  banner behaviour, support user and admin views, break-glass admin controls
  and viewer, onboarding card, help tooltips and the moved hardcoded strings.
- Live check on `secondbrain-test`: migration applied, legal and support pages
  render in multiple languages, onboarding card appears for a fresh workspace,
  support round-trip and break-glass grant/read/revoke work with audit rows.
