# Post-launch improvements

Requirements and improvements recorded for after the initial launch. Nothing
in this document is scheduled in Phases 1–6, and none of it is implemented
yet. Each item is a product requirement plus a design sketch; implementation
needs its own phase, ADRs and open-question resolution.

## 1. Daily dashboard with connected social sources and interest learning

**Status:** recorded post-launch requirement. Not implemented; not part of
Phases 1–6.

### Goal

Give each user a finite, calm **Daily dashboard** assembled from their own
connected accounts on:

- **Reddit**
- **Facebook** (including groups the user is a member of)
- **Threads**
- **Instagram**

On each item the user can mark **Interested** or **Not interested**. The
system learns from these marks (and, if enabled, quiet implicit signals such
as opening or saving an item) to refine future dashboards: show more of what
the user marks interested, less of what they reject, and keep some
exploration so the feed does not collapse into a narrow bubble.

The dashboard is a read-only digest. It does not post, comment, like, share or
modify anything on connected platforms.

### ADHD-friendly constraints

- **Finite by design:** a bounded number of items per source per day (for
  example 5–15 total across sources, configurable), no infinite scroll and no
  auto-refresh loop. When the user reaches the end, the dashboard says so.
- **Calm presentation:** one card per item with source, community/author,
  title/teaser, age and a single primary action. No autoplay, no red unread
  counters, no urgency styling.
- **Explicit, low-effort feedback:** two buttons per card — *Interested* and
  *Not interested* — keyboard-accessible, with visible selected state and
  undo. Feedback is optional; ignoring an item is a valid signal too.
- **No dark patterns:** no streaks, no "you missed X posts", no notifications
  about the dashboard unless the user opts in.
- **Explainability:** a small "Why this?" note per item (for example
  "Because you marked similar posts in r/rust interested") and a one-click
  "Reset what the dashboard learned from me".
- **Performance:** dashboard generation is a background job before the user's
  chosen daily time; opening it reads stored results, never blocks on external
  APIs.

### Source integration feasibility (to verify before building)

Each source is a separate adapter behind one interface. The design must not
assume access is guaranteed; all four are subject to platform terms and API
review.

| Source | Likely read path | Known constraints to verify |
| --- | --- | --- |
| Reddit | Reddit OAuth API (read scopes: feed, saved/subscribed subreddits) | OAuth app registration, API terms, rate limits and possible commercial-use terms; no scraping |
| Facebook | Facebook Graph API (user feed, managed groups where the app has Group API access) | App review and permissions; personal feed access is restricted; group feed access requires membership and approved permissions; Graph API version changes |
| Threads | Threads API (Meta) | Limited scopes and endpoints (own profile/post insights etc.); verify whether the home feed/threads of followed accounts can be read for a third-party app |
| Instagram | Instagram Graph/Basic Display API | Personal "following" feed is not generally available to third-party apps; usually only own media or business accounts; verify before promising a feed |

If a platform does not permit reading the required feed through official APIs,
the product must say so plainly for that source rather than scrape or bypass
terms. Possible acceptable fallbacks to evaluate: user-saved links, manual
import, or RSS-like official exports where the platform offers them.

### Architecture sketch

1. **Connections.** A user connects an account per source with OAuth. Tokens
   are stored like other BYO credentials: envelope-encrypted, write-only,
   scoped to the tenant/user connection, never logged and never sent to the
   browser. Only read-only scopes are requested. Users can disconnect and
   delete data per source. Provider token revocation and platform
   data-deletion callbacks are handled.
2. **Ingestion (Temporal workflows).** Per connection, a scheduled workflow
   fetches new items (with per-source rate limits, backoff and cursor state),
   normalizes them into a common item shape (source, external ID, community /
   author, title, teaser, media metadata, permalink, published time, language)
   and stores them under tenant context. No full article/body scraping beyond
   what the platform API returns. Deduplicate by `(tenant_id, source,
   external_id)`.
3. **Dashboard composition (Temporal workflow).** For each user with the
   dashboard enabled, a daily run chooses a bounded set of items from the
   stored candidate pool, applies the user's ranking profile, applies source
   balance rules (so one source does not crowd out others), and stores a
   `dashboard` snapshot for the day. The dashboard is a stored artifact, not a
   live query against external APIs.
4. **Feedback loop.** "Interested" / "Not interested" writes an explicit
   `dashboard_feedback` event with item features and the ranking profile
   version. A lightweight learning job updates the per-user profile: a
   deterministic feature model over content signals (source, community/group,
   author, keywords, topics, recency) plus, when the user has a configured AI
   provider, embeddings similarity as one additional feature. Explicit marks
   dominate; quiet implicit signals (open, save, dismiss) only contribute if
   the user opts in. Recency decay and small exploration prevent feedback
   loops; negative marks are respected quickly but still allow a changed
   interest later.
5. **Optional AI.** Ranking works without any AI provider using transparent
   deterministic features and keyword/topic extraction. If the user has a
   bring-your-own AI configuration (ADR 0005), an embedding model can supply
   semantic similarity and topic features, metered in `ai_usage` like every
   other AI call. No platform credential is used for AI.
6. **No posting.** All platform adapters are read-only. The system never
   creates posts, comments, reactions, follows or messages on connected
   accounts.

### Proposed data model (tenant-scoped, forced RLS)

| Table | Key columns | Notes |
| --- | --- | --- |
| `social_connections` | `id`, `tenant_id`, `user_id`, `source` (`reddit`, `facebook`, `threads`, `instagram`), `external_account_id`, `encrypted_tokens`, `scopes`, `status`, `last_synced_at`, `created_at`, `deleted_at` | Encrypted OAuth tokens, write-only API, one connection per source per user; user-scoped rows isolated like personal AI configs. |
| `social_items` | `id`, `tenant_id`, `source`, `external_id`, `community_or_group`, `author`, `title`, `teaser`, `permalink`, `media_metadata jsonb`, `published_at`, `fetched_at`, `content_hash`, `embedding vector(N) nullable` | Normalized read-only items from platform APIs. Retention is configurable; platform terms and user choice decide. Unique `(tenant_id, source, external_id)`. |
| `dashboard_snapshots` | `id`, `tenant_id`, `user_id`, `for_date`, `items jsonb` (ordered item IDs with reasons), `profile_version`, `created_at` | Daily stored dashboard; opening it does no external calls. |
| `dashboard_feedback` | `id`, `tenant_id`, `user_id`, `item_id`, `source`, `signals jsonb` (features at feedback time), `mark` (`interested`, `not_interested`, `opened`, `saved`), `created_at` | Explicit marks (and opt-in implicit signals) used for learning; exportable/deletable. |
| `ranking_profiles` | `tenant_id`, `user_id`, `version`, `weights jsonb`, `updated_at` | Per-user learned profile with versioning; reset creates a fresh version. |

All tables carry `tenant_id`, composite keys/FKs including it, and forced
RLS. Connections and profiles are per user; workspace admins cannot read
another user's social connections or feedback.

### API sketch

- `GET /v1/workspaces/{tenant}/dashboard/today` — stored daily dashboard for
  the requesting user.
- `POST /v1/workspaces/{tenant}/dashboard/feedback` — `{item_id, mark}`;
  idempotent per user/item/mark.
- `POST /v1/workspaces/{tenant}/dashboard/reset` — discard learned profile.
- `GET/POST/DELETE /v1/workspaces/{tenant}/social-connections` — connect
  (returns OAuth authorize URL), list status, disconnect/delete data.
- `POST /v1/oauth/{source}/callback` — OAuth callback (state/PKCE verified).

Rate limits per user and per source; connection and dashboard features are
opt-in per user and can be disabled by workspace policy.

### Privacy and security

- OAuth tokens are high-sensitivity secrets: envelope-encrypted at rest,
  write-only, excluded from exports/logs/telemetry, revocable per connection,
  purged on disconnect and tenant deletion.
- Fetched social items are personal data from third-party platforms. State
  clearly in the privacy policy what is stored, for how long, and how a user
  deletes it; default to a short retention for raw items and keep only
  feedback/aggregate profile longer if the user keeps the feature enabled.
- Platform terms, developer policies and data-deletion callbacks are a launch
  gate for each source; no scraping, no credential sharing with the browser.
- Feedback and profiles are per user and never used for other users,
  workspace reporting or advertising.
- The dashboard never sends content to AI providers unless the user enabled AI
  and the ranking feature is opted in; AI usage is metered in `ai_usage`.

### Tests and gates when implemented

- Adapter contract tests with recorded fixtures per source; rate-limit and
  token-refresh failure handling; no write endpoints exist on adapters.
- Tenant/user isolation tests for connections, items, snapshots, feedback and
  profiles (including admins not seeing personal rows).
- Learning tests: explicit marks shift ranking in the expected direction,
  "not interested" reduces similar items, exploration remains bounded, profile
  reset clears influence, feedback is idempotent, no cross-user influence.
- ADHD UX tests: finite item count, no infinite scroll/autoplay, keyboard
  feedback with undo, accessibility (axe) and calm default styling.
- Privacy tests: tokens and item content never appear in logs, telemetry or
  exports; disconnect and tenant purge remove all derived data.

### Open questions for this feature

- Which sources can actually provide the required read access through official
  APIs (especially Facebook groups, Threads and Instagram home feeds)?
- Explicit feedback only, or also opt-in implicit signals (open/save/dismiss)?
- Default dashboard size, mix across sources and daily delivery time; is it a
  view, an in-app notification, or both?
- Retention period for fetched social items versus feedback/profile data.
- Whether embeddings from a BYO AI provider are allowed to improve ranking, or
  ranking stays purely deterministic at first.
- Workspace policy: can a workspace disable the daily dashboard for members?
- How to handle cold start (popular/recency mix, onboarding topic picker, or
  nothing until the user gives a few marks).
