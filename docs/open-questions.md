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
| Q3 | Job system | Temporal, Inngest | **Decided: Temporal** — [ADR 0008](decisions/0008-job-system.md); server deferred to phase 2+ | Resolved |
| Q4 | Realtime provider | Liveblocks, PartyKit (cloud or self-hosted) | Undecided; evaluate cost, residency, revocation | Phase 3 |
| Q5 | Mobile approach | PWA only, PWA + Capacitor, Expo | PWA first, Capacitor wrapper when native needed | Phase 2 (start), phase 6 (wrapper) |
| Q6 | Graph rendering library | react-force-graph, Cytoscape.js | react-force-graph for local exploration | Phase 4 |
| Q7 | External search engine | Meilisearch, Typesense, Postgres FTS only | Postgres FTS first; evaluate engine in phase 4 | Phase 4 |
| Q8 | Embedding provider/model and dimension | Configured per tenant/provider capability; presets and dimension migration | **Decided: BYO, opt-in semantic indexing** — [ADR 0005](decisions/0005-byo-ai-usage-ledger.md); default provider models/dimensions TBD | Phase 4 |
| Q9 | Reranker provider/model | Configured per tenant/provider capability; optional | **Decided: BYO, opt-in reranking** — [ADR 0005](decisions/0005-byo-ai-usage-ledger.md); supported provider presets TBD | Phase 4 |
| Q10 | AI orchestration split | Next.js BFF runs Vercel AI SDK streaming; Python runs retrieval/provider resolution/usage; hybrid | Undecided; retrieval, BYO credential resolution and usage recording must stay tenant/user-scoped server-side (ADR 0005) | Phase 5 |
| Q11 | Multilingual FTS | `simple` config, per-document language, generated columns | Undecided; must handle mixed-language notes predictably | Phase 2 |
| Q12 | Version history granularity | Every save, time-based snapshots | Snapshot frequency TBD; retention unlimited per [ADR 0004](decisions/0004-unlimited-data-retention.md) | Phase 2 |
| Q13 | Repository license | MIT, Apache-2.0, AGPL, CC BY-SA for docs + software license later | **Decided: MIT** — [ADR 0001](decisions/0001-mit-license.md) | Resolved |
| Q14 | Hosting and Silo specifics | Existing cluster details, bucket names, versioning policy, domains | **Decided: spainip-k3s, secondbrain-test namespace, kerk1v Fleet workspace, sb-test.kerkhoff.es, GHCR images** — [ADR 0009](decisions/0009-hosting-k3s-test.md); Silo bucket deferred to phase 2 | Resolved (test) |
| Q15 | Managed vs self-hosted PostgreSQL | Managed with pgvector/PITR, self-hosted | **Decided: self-hosted PostgreSQL 16 + pgvector on retained PVC for test** — [ADR 0010](decisions/0010-self-hosted-postgresql-pgvector.md) | Resolved (revisit before production) |
| Q16 | Email/push providers | Provider choice, or in-app only initially | In-app reminders first | Phase 1/2 |
| Q17 | Observability backend and tenant attribute | Self-hosted or SaaS; raw vs hashed `tenant_id` | **Decided: OpenTelemetry with self-hosted collector target; random internal UUIDs allowed as restricted attributes** — [ADR 0011](decisions/0011-observability-opentelemetry.md) | Resolved |
| Q18 | Billing and plans | Whether billing exists, quota tiers for storage/AI | **Decided: SaaS with subscription tiers** — [ADR 0003](decisions/0003-saas-subscription-tiers.md) | Resolved (plans/prices before launch) |
| Q19 | Viewer and member permissions details | Can viewers use AI? Can members export own content? | Owner/admin export; viewer AI read-only TBD | Phase 2 |
| Q20 | End-to-end encryption stance | None (server can read for search/AI), optional encrypted notebooks later | **Decided: no E2EE** — [ADR 0002](decisions/0002-no-end-to-end-encryption.md) | Resolved |
| Q21 | Client cache/state library | TanStack Query, SWR, custom store, none beyond RSC | **Decided: TanStack Query** — [ADR 0012](decisions/0012-client-cache-state.md) | Resolved |
| Q22 | Cross-workspace sharing/collaboration | None in v1, explicit guest access later | Out of scope; would need a grant model | Later |
| Q23 | Data retention periods | Deleted-content grace window, audit retention, telemetry retention, backup retention | **Decided: unlimited for active workspaces; volume by subscription tier** — [ADR 0004](decisions/0004-unlimited-data-retention.md) | Resolved (over-quota policy before launch) |
| Q24 | Attachment scanning implementation | ClamAV worker, external scanning service | Undecided | Phase 2 |
| Q25 | Notification channels and quiet hours defaults | In-app only first; email/push later | In-app first, opt-in others | Phase 2 |
| Q26 | AI provider disclosure/terms UX and legal treatment of user-selected providers | Metadata/links per provider preset, privacy policy wording | **Decided: BYO providers selected by user/tenant, not bundled** — [ADR 0005](decisions/0005-byo-ai-usage-ledger.md); disclosure UX/legal wording open | Phase 5 |
| Q27 | Provider registry expansion and custom endpoints | OpenAI, Anthropic, DeepSeek first; custom OpenAI-compatible base URLs? | Registry extensible; custom endpoint policy undecided | Phase 5 |
| Q28 | AI price catalog maintenance, currency and default budgets | Operator-maintained versioned catalog; soft/hard budget defaults per tier | Undecided | Phase 5 / before launch |

When an item is resolved:

1. Write an ADR under `docs/decisions/`.
2. Update the row with **Decided** and a link to the ADR.
3. Update the affected design documents.
