# Architecture decision records

Design choices that affect more than one subsystem are recorded as ADRs so the
reasoning outlives the conversation that produced it.

## When to write one

- Choosing between the alternatives listed in
  [open-questions.md](../open-questions.md).
- Changing a previously accepted decision.
- Introducing a new external dependency, data store or trust boundary.

Small implementation details do not need an ADR.

## Lifecycle

- **Proposed** — written for discussion; not binding.
- **Accepted** — decision in force; update the affected design docs and mark
  the item in `open-questions.md` as decided.
- **Rejected** — kept for history with the reason.
- **Superseded** — replaced by a newer ADR; link both.

## Filename and format

`NNNN-short-title.md`, zero-padded and sequential (for example
`0001-python-web-framework.md`).

```markdown
# NNNN — Title

- Status: Proposed | Accepted | Rejected | Superseded by NNNN
- Date: YYYY-MM-DD
- Deciders: names or roles

## Context

What problem or constraint requires a decision. Include the facts that bound
the options (tenant isolation, ADHD UX, stack constraints, operations).

## Options considered

1. Option A — description, pros, cons.
2. Option B — description, pros, cons.

## Decision

The chosen option, stated plainly, or "pending" while Proposed.

## Consequences

What becomes easier, what becomes harder, follow-up work, migration or
rollback implications.

## Verification

How the implementation will prove the decision works (tests, benchmarks,
operational checks).
```

## Current records

- [0001 — MIT License](0001-mit-license.md) — Accepted
- [0002 — No end-to-end encryption](0002-no-end-to-end-encryption.md) — Accepted
- [0003 — SaaS with subscription tiers](0003-saas-subscription-tiers.md) — Accepted
- [0004 — Unlimited data retention with tier-based volume limits](0004-unlimited-data-retention.md) — Accepted
- [0005 — Bring-your-own AI providers with usage ledger](0005-byo-ai-usage-ledger.md) — Accepted
- [0006 — Python web framework: FastAPI](0006-python-web-framework.md) — Accepted
- [0007 — Persistence tooling: SQLAlchemy 2 async and Alembic](0007-persistence-tooling.md) — Accepted
- [0008 — Job system: Temporal](0008-job-system.md) — Accepted
- [0009 — Test hosting on k3s and Fleet](0009-hosting-k3s-test.md) — Accepted
- [0010 — Self-hosted PostgreSQL with pgvector for the test cluster](0010-self-hosted-postgresql-pgvector.md) — Accepted
- [0011 — Observability: OpenTelemetry with self-hosted OTLP backend](0011-observability-opentelemetry.md) — Accepted
- [0012 — Client cache and state: TanStack Query](0012-client-cache-state.md) — Accepted
- [0013 — Phase 2 scope, mobile, languages and offline boundary](0013-phase2-scope-mobile-languages.md) — Accepted
- [0014 — Document version granularity: debounced save and session end](0014-version-granularity.md) — Accepted
- [0015 — Full-text search uses the `simple` configuration](0015-fts-language-simple.md) — Accepted
- [0016 — Attachments: Silo bucket, limits and deferred scanning](0016-attachments-silo-limits-scanning.md) — Accepted
- [0017 — Deploy self-hosted Temporal in Phase 2](0017-temporal-self-hosted-phase2.md) — Accepted
- [0018 — Viewer and member permissions](0018-viewer-member-permissions.md) — Accepted
- [0019 — Notifications: in-app only and default quiet hours](0019-notifications-quiet-hours.md) — Accepted
- [0020 — Realtime provider: self-hosted Yjs server in k3s](0020-realtime-provider-self-hosted.md) — Accepted
- [0021 — Phase 3 collaboration scope, presence, snapshot cadence and offline scope](0021-phase3-collaboration-presence-offline.md) — Accepted
- [0022 — Presigned-URL hardening deferred to Phase 6](0022-s3-hardening-deferred-phase6.md) — Accepted
- [0023 — Phase 4 graph: Cytoscape.js, internal links only, local plus capped workspace graph](0023-phase4-graph-cytoscape-links-capped.md) — Accepted
- [0024 — Deploy Meilisearch as the optional Phase 4 search projection](0024-meilisearch-deployment-phase4.md) — Accepted
- [0025 — Phase 4 BYO provider registry: capability-driven OpenAI, Anthropic and DeepSeek; OpenAI embeddings; Cohere and Voyage rerankers](0025-phase4-byo-providers-embeddings-rerank.md) — Accepted; embedding-provider and reranker portions superseded by [0029](0029-local-embeddings-e5-small.md) and [0030](0030-local-reranker-ms-marco-minilm.md)
- [0026 — BYO credential scopes, workspace semantic opt-in and AES-256-GCM encryption](0026-credential-scopes-semantic-optin-encryption.md) — Accepted
- [0027 — AI price catalog in USD and optional soft/hard budgets](0027-ai-price-catalog-currency-budgets.md) — Accepted
- [0028 — Phase 4 retrieval defaults: chunking, hybrid fusion, reranking and graph limits](0028-phase4-chunking-hybrid-graph-defaults.md) — Accepted
- [0029 — Local CPU embeddings with multilingual-e5-small; no external embedding providers](0029-local-embeddings-e5-small.md) — Accepted; implemented with [0030](0030-local-reranker-ms-marco-minilm.md)
- [0030 — Local CPU reranking with ms-marco-MiniLM-L-6-v2; external embedding and rerank providers removed](0030-local-reranker-ms-marco-minilm.md) — Accepted
- [0031 — Editor: TipTap (ProseMirror) replaces BlockNote; content schema v2 with inline attachment images](0031-editor-tiptap-images-v2.md) — Accepted
- [0032 — Wiki links as inline wikiLink nodes in the editor, synced to document_links and the graph](0032-wikilink-nodes-editor-graph.md) — Accepted
- [0033 — Deleting notes: soft delete, visible Trash with restore, and permanent delete](0033-note-delete-trash-restore.md) — Accepted
- [0034 — Four selectable workspace themes with Quiet Rail as the default](0034-four-themes-quiet-rail-default.md) — Accepted
- [0035 — Graph view: declutter visuals, calmer layouts and canvas controls](0035-graph-view-declutter.md) — Accepted
- [0036 — Phase 5 AI assistant: scope, orchestration, providers, history and limits](0036-phase5-ai-scope-and-orchestration.md) — Accepted; implemented (ADR 0037)
- [0037 — Phase 5 AI assistant implementation](0037-phase5-ai-implementation.md) — Accepted; implemented
- [0038 — SaaS account layer: registration, member management, operator console, billing and email](0038-saas-account-layer.md) — Accepted; implemented via ADRs 0039–0041
- [0039 — Account layer implementation: built-in password accounts, SMTP e-mail, members, operator console and plan limits](0039-account-layer-local-auth-implementation.md) — Accepted; implemented
- [0040 — Operator-managed plan catalog with limits and monthly/yearly pricing](0040-operator-plan-catalog-pricing.md) — Accepted; implemented
- [0041 — Stripe Billing integration: Checkout, Customer Portal and signed webhooks](0041-stripe-billing-integration.md) — Accepted; implemented (live keys pending)
- [0042 — Launch polish: ten languages, legal pages and cookie consent, break-glass, support inbox, onboarding and inline help](0042-launch-polish-i18n-legal-support.md) — Accepted; implemented
- [0043 — Cross-space links between notes](0043-cross-space-links.md) — Accepted; implemented
- [0044 — Resizable images with captions and document summaries](0044-resizable-images-captions-document-summaries.md) — Accepted; implemented
- [0045 — Text alignment (left, center, right) in the WYSIWYG editor](0045-text-alignment.md) — Accepted; implemented
- [0046 — Local tag suggestions using existing embeddings](0046-local-tag-suggestions.md) — Accepted; implemented
- [0047 — Admin-assigned non-paid plans and restricted plan access ("Socios ASPATHI")](0047-admin-plans-and-socios-aspathi.md) — Accepted; implemented
- [0048 — PARA structure and CODE workflow support](0048-para-code-workflow.md) — Accepted; implemented
- [0049 — Permanent deletion of archived spaces](0049-permanent-delete-archived-spaces.md) — Accepted; implemented
- [0050 — Drag-and-drop attachments and inline file cards](0050-drag-drop-attachments-file-cards.md) — Accepted; implemented
- [0051 — Local accounts as the only identity system](0051-local-accounts-only.md) — Accepted; implemented
- [0052 — Google and Apple sign-in for local accounts (post-MVP)](0052-google-apple-sign-in.md) — Proposed; post-MVP; not implemented
- [0053 — Plans belong to users and apply to all workspaces they own](0053-user-owned-plans.md) — Accepted; implemented (migrations `0018_user_plans`, `0019_usage_distinct_members`)
- [0054 — Separate admin workspaces page and user-targeted break-glass access](0054-admin-workspaces-page-and-user-break-glass.md) — Accepted; implemented (migration `0020_break_glass_user_target`)
- [0055 — Users can create, rename and delete workspaces](0055-workspace-create-rename-delete.md) — Accepted; implemented
- [0056 — One account per email address](0056-unique-email-accounts.md) — Accepted; implemented (migration `0021_user_email_unique`)
- [0057 — Authenticated upload fallback and bucket CORS for attachments](0057-attachment-upload-fallback-and-cors.md) — Accepted; superseded by [0058](0058-attachments-via-api-only.md)
- [0058 — Attachment uploads and downloads go through the API only](0058-attachments-via-api-only.md) — Accepted; implemented
- [0059 — Attachment thumbnails generated at upload and displayed at their aspect ratio](0059-attachment-thumbnails-at-upload.md) — Accepted; implemented
- [0060 — Plan quota edits propagate to all users and invite UI follows the plan limit](0060-plan-quota-propagation-and-invite-visibility.md) — Accepted; implemented
- [0061 — Users can change their own password](0061-user-password-change.md) — Accepted; implemented (migration `0022_user_password_changed`)
- [0062 — User data export and import as a workspace-structured ZIP](0062-export-import-zip.md) — Accepted; implemented
- [0063 — Hetzner Object Storage is not a bottleneck at 50–100 users](0063-object-storage-not-a-bottleneck.md) — Accepted
- [0064 — Attachment malware scanning in a separate ClamAV container](0064-attachment-virus-scanning.md) — Accepted; implemented
