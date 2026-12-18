# Open questions

**Status:** decision register. Open items are unresolved; rows marked
**Decided** link to an accepted ADR. Do not implement an unresolved choice
silently. When a decision is accepted, write an ADR (see
[decisions/README.md](decisions/README.md)), mark it **Decided** here and
link the ADR.

| ID | Question | Options | Proposal so far | Decide by |
| --- | --- | --- | --- | --- |
| Q1 | Python web framework | FastAPI, Litestar, Flask/Django | **Decided: FastAPI** — [ADR 0006](decisions/0006-python-web-framework.md) | Resolved |
| Q2 | Persistence tooling | SQLAlchemy 2 + Alembic, raw SQL + migrations | **Decided: SQLAlchemy 2 async + Alembic** — [ADR 0007](decisions/0007-persistence-tooling.md) | Resolved |
| Q3 | Job system | Temporal, Inngest | **Decided: Temporal** — [ADR 0008](decisions/0008-job-system.md); self-hosted Temporal server + worker in `secondbrain-test` in Phase 2 — [ADR 0017](decisions/0017-temporal-self-hosted-phase2.md) | Resolved |
| Q4 | Realtime provider | Liveblocks, PartyKit (cloud or self-hosted), self-hosted Yjs server in k3s | **Decided: self-hosted Yjs server in k3s (PartyKit self-hosted or Hocuspocus/y-websocket; implementation detail settled in Phase 3)** — [ADR 0020](decisions/0020-realtime-provider-self-hosted.md) | Resolved |
| Q5 | Mobile approach | PWA only, PWA + Capacitor, Expo | **Decided: PWA + Capacitor wrapper now** (no Expo) — [ADR 0013](decisions/0013-phase2-scope-mobile-languages.md) | Resolved |
| Q6 | Graph rendering library | react-force-graph, Cytoscape.js | react-force-graph for local exploration | Phase 4 |
| Q7 | External search engine | Meilisearch, Typesense, Postgres FTS only | Postgres FTS first; evaluate engine in phase 4 | Phase 4 |
| Q8 | Embedding provider/model and dimension | Configured per tenant/provider capability; presets and dimension migration | **Decided: BYO, opt-in semantic indexing** — [ADR 0005](decisions/0005-byo-ai-usage-ledger.md); default provider models/dimensions TBD | Phase 4 |
| Q9 | Reranker provider/model | Configured per tenant/provider capability; optional | **Decided: BYO, opt-in reranking** — [ADR 0005](decisions/0005-byo-ai-usage-ledger.md); supported provider presets TBD | Phase 4 |
| Q10 | AI orchestration split | Next.js BFF runs Vercel AI SDK streaming; Python runs retrieval/provider resolution/usage; hybrid | Undecided; retrieval, BYO credential resolution and usage recording must stay tenant/user-scoped server-side (ADR 0005) | Phase 5 |
| Q11 | Multilingual FTS | `simple` config, per-document language, generated columns | **Decided: `simple` configuration for all notes** — [ADR 0015](decisions/0015-fts-language-simple.md) | Resolved |
| Q12 | Version history granularity | Debounced save + session end, time-based snapshots | **Decided: debounced save + session end, skipped when content hash unchanged** — [ADR 0014](decisions/0014-version-granularity.md) | Resolved |
| Q13 | Repository license | MIT, Apache-2.0, AGPL, CC BY-SA for docs + software license later | **Decided: MIT** — [ADR 0001](decisions/0001-mit-license.md) | Resolved |
| Q14 | Hosting and Silo specifics | Existing cluster details, bucket names, versioning policy, domains | **Decided: spainip-k3s, secondbrain-test namespace, kerk1v Fleet workspace, sb-test.kerkhoff.es, GHCR images** — [ADR 0009](decisions/0009-hosting-k3s-test.md); Silo bucket `secondbrain-test`, private, no versioning — [ADR 0016](decisions/0016-attachments-silo-limits-scanning.md) | Resolved (test) |
| Q15 | Managed vs self-hosted PostgreSQL | Managed with pgvector/PITR, self-hosted | **Decided: self-hosted PostgreSQL 16 + pgvector on retained PVC for test** — [ADR 0010](decisions/0010-self-hosted-postgresql-pgvector.md) | Resolved (revisit before production) |
| Q16 | Email/push providers | Provider choice, or in-app only initially | **Decided for Phase 2: in-app only; email/push deferred to a later phase** — [ADR 0019](decisions/0019-notifications-quiet-hours.md) | Resolved (Phase 2) |
| Q17 | Observability backend and tenant attribute | Self-hosted or SaaS; raw vs hashed `tenant_id` | **Decided: OpenTelemetry with self-hosted collector target; random internal UUIDs allowed as restricted attributes** — [ADR 0011](decisions/0011-observability-opentelemetry.md) | Resolved |
| Q18 | Billing and plans | Whether billing exists, quota tiers for storage/AI | **Decided: SaaS with subscription tiers** — [ADR 0003](decisions/0003-saas-subscription-tiers.md) | Resolved (plans/prices before launch) |
| Q19 | Viewer and member permissions details | Can viewers use AI? Can members export own content? | **Decided: viewers read-only, no AI; members use AI and export own content; owner/admin export workspace** — [ADR 0018](decisions/0018-viewer-member-permissions.md) | Resolved |
| Q20 | End-to-end encryption stance | None (server can read for search/AI), optional encrypted notebooks later | **Decided: no E2EE** — [ADR 0002](decisions/0002-no-end-to-end-encryption.md) | Resolved |
| Q21 | Client cache/state library | TanStack Query, SWR, custom store, none beyond RSC | **Decided: TanStack Query** — [ADR 0012](decisions/0012-client-cache-state.md) | Resolved |
| Q22 | Cross-workspace sharing/collaboration | None in v1, explicit guest access later | Out of scope; would need a grant model | Later |
| Q23 | Data retention periods | Deleted-content grace window, audit retention, telemetry retention, backup retention | **Decided: unlimited for active workspaces; volume by subscription tier** — [ADR 0004](decisions/0004-unlimited-data-retention.md) | Resolved (over-quota policy before launch) |
| Q24 | Attachment scanning implementation | ClamAV worker, external scanning service | **Decided for Phase 2: deferred scanning with compensating controls; scanning must be enabled before production** — [ADR 0016](decisions/0016-attachments-silo-limits-scanning.md); final scanner implementation still to choose | Resolved (Phase 2) / open before production |
| Q25 | Notification channels and quiet hours defaults | In-app only first; email/push later | **Decided: in-app only; default quiet hours 22:00–08:00 local, editable per user** — [ADR 0019](decisions/0019-notifications-quiet-hours.md) | Resolved |
| Q26 | AI provider disclosure/terms UX and legal treatment of user-selected providers | Metadata/links per provider preset, privacy policy wording | **Decided: BYO providers selected by user/tenant, not bundled** — [ADR 0005](decisions/0005-byo-ai-usage-ledger.md); disclosure UX/legal wording open | Phase 5 |
| Q27 | Provider registry expansion and custom endpoints | OpenAI, Anthropic, DeepSeek first; custom OpenAI-compatible base URLs? | Registry extensible; custom endpoint policy undecided | Phase 5 |
| Q28 | AI price catalog maintenance, currency and default budgets | Operator-maintained versioned catalog; soft/hard budget defaults per tier | Undecided | Phase 5 / before launch |
| Q29 | UI languages for Phase 2 | English only, English + Spanish, Spanish first | **Decided: English + Spanish from the start with i18n scaffolding** — [ADR 0013](decisions/0013-phase2-scope-mobile-languages.md) | Resolved |
| Q30 | Offline scope for Phase 2 | Capture queue only, capture + read-only cache, full offline editing | **Decided: offline capture queue only; note editing offline waits for Yjs in Phase 3** — [ADR 0013](decisions/0013-phase2-scope-mobile-languages.md) | Resolved |
| Q31 | Attachment limits and allowlist | 100 MB images/PDF/text/Office, 25 MB images/PDF/text, custom | **Decided: 100 MB max, images/PDF/text-Markdown/Office allowlist, per-tenant quota configurable** — [ADR 0016](decisions/0016-attachments-silo-limits-scanning.md) | Resolved |
| Q32 | Phase 2 delivery scope | Full roadmap, trimmed MVP, editor + capture first | **Decided: full Phase 2 roadmap as written** — [ADR 0013](decisions/0013-phase2-scope-mobile-languages.md) | Resolved |
| Q33 | Daily dashboard source API feasibility (post-launch) | Official read APIs for Reddit, Facebook (incl. groups), Threads, Instagram; fallbacks where access is unavailable | Open; verify each source before scheduling (see [post-launch-improvements.md](post-launch-improvements.md)) | Post-launch planning |
| Q34 | Daily dashboard feedback signals (post-launch) | Explicit marks only vs opt-in implicit signals (open/save/dismiss) | Explicit only proposed; implicit opt-in undecided | Post-launch planning |
| Q35 | Daily dashboard size, source mix and delivery (post-launch) | Bounded daily item count, source balance, delivery time/channel | Undecided; finite, calm dashboard required | Post-launch planning |
| Q36 | Retention for fetched social items vs learned profile (post-launch) | Short raw-item retention vs keep all while enabled | Undecided; privacy policy must state it | Post-launch planning |
| Q37 | Ranking with AI embeddings (post-launch) | Deterministic features only vs optional BYO embeddings | Deterministic first proposed; BYO embeddings optional | Post-launch planning |
| Q38 | Workspace policy for daily dashboard (post-launch) | Allow/disable per user vs workspace admin control | Undecided | Post-launch planning |
| Q39 | Phase 3 collaboration default | All notes live, opt-in per note, only when 2+ members open | **Decided: all notes live by default; viewers read-only; debounced save fallback retained** — [ADR 0021](decisions/0021-phase3-collaboration-presence-offline.md) | Resolved |
| Q40 | Phase 3 presence default | Names + cursors, avatars only, off by default | **Decided: names + cursors for members; Focus Mode hides; viewers do not broadcast cursors** — [ADR 0021](decisions/0021-phase3-collaboration-presence-offline.md) | Resolved |
| Q41 | Phase 3 snapshot cadence | 3-5 s idle + disconnect, 10-15 s, explicit save + disconnect | **Decided: 3-5 s idle (approx. 4 s) + disconnect, content-hash dedupe, explicit Save also snapshots** — [ADR 0021](decisions/0021-phase3-collaboration-presence-offline.md) | Resolved |
| Q42 | Phase 3 offline scope | Recent ~20 notes + new notes, all notes, manual per-note | **Decided: recent ~20 notes per user/workspace cached in IndexedDB plus offline-created new notes synced on reconnect** — [ADR 0021](decisions/0021-phase3-collaboration-presence-offline.md) | Resolved |
| Q43 | Presigned-URL hardening timing | Include in Phase 3, defer to Phase 6 | **Decided: deferred to Phase 6** — [ADR 0022](decisions/0022-s3-hardening-deferred-phase6.md) | Resolved |

When an item is resolved:

1. Write an ADR under `docs/decisions/`.
2. Update the row with **Decided** and a link to the ADR.
3. Update the affected design documents.
