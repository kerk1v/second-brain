# 0018 — Viewer and member permissions

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Phase 2 adds exports, reminders and (later) AI features. Open question Q19
asked whether viewers can use AI and whether members can export their own
content.

## Options considered

1. Viewers strictly read-only (no AI); members use AI and can export their
   own content; owner/admin export the whole workspace.
2. Viewers get read-only AI summaries; export restricted to owner/admin.
3. Strictest: viewers no AI, members no export, only owner/admin export.

## Decision

Adopt option 1:

- **Viewer:** read documents and attachments only. No AI features (no
  summaries), no reminders, no writes, no export.
- **Member:** create/edit documents, upload attachments, use AI features when
  configured and allowed by workspace policy, create reminders, and **export
  content they created** (documents where they are the author, attachments
  they uploaded) plus their own account/usage data. They cannot export the
  whole workspace.
- **Owner/admin:** export the whole workspace bundle (all documents,
  attachments, metadata, usage ledger), manage workspace settings and
  permissions.
- Export requests are audited with actor and tenant; exports use temporary
  storage with expiry and never include provider credentials or other
  tenants' data.

## Consequences

- Export implementation must support a member-scoped export filter
  (`created_by = requesting user` for documents and uploader for attachments)
  in addition to the workspace export.
- Viewer UI hides/disable AI and reminder actions; the API enforces the same
  rules (deny by default).
- When AI ships in Phase 5, viewers do not receive AI access unless a later
  ADR changes this.

## Verification

- Authorization matrix tests cover viewer denial (AI, reminders, writes,
  export), member own-content export, member denial of workspace export, and
  owner/admin workspace export.
