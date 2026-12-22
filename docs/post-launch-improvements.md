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

## 2. Google and Apple sign-in for local accounts

**Status:** recorded post-launch requirement (after MVP). Not implemented; not
part of Phases 1–6. Recorded as a Proposed ADR in
[0052](decisions/0052-google-apple-sign-in.md).

### Goal

Let users **register and sign in with Google or Apple** in addition to the
built-in local email/password accounts (ADR 0039, ADR 0051). A Google/Apple
sign-in creates or resumes the same local user and personal workspace as
password registration; sessions, memberships, roles, operator access, plan
limits and tenant isolation do not change.

- Sign-in and sign-up pages show "Continue with Google" and "Continue with
  Apple" buttons when the provider is configured for that deployment, above
  the existing email/password form.
- A first social sign-in creates a local account and personal workspace if no
  account uses that verified email; otherwise it follows the linking rules
  below. Users can later add or remove sign-in methods in
  Settings → Sign-in methods. Password login and password reset keep working.
- This is **in-app OIDC**, not a hosted identity provider: the Python API owns
  the authorization-code flow, identity table and provider secrets, matching
  ADR 0051 (local accounts only).

### ADHD-friendly constraints

- Two clear, equal-weight buttons with the provider's brand sign-in label and
  icon; no modal interstitials, no forced social sign-in, no hidden email
  form.
- Explicit states: redirecting, cancelling (a normal return to the sign-in
  page with a calm message), and clear, non-blaming errors for unverified
  email, an existing account, or a last-sign-in-method restriction.
- One click to return to the page the user came from; no extra onboarding
  beyond the existing first-run checklist.
- Buttons and error messages are keyboard accessible, meet contrast and target
  sizes, and are translated in all ten locales.

### Non-goals

- Do not request provider API scopes beyond `openid email profile` (Google)
  and `openid email name` (Apple). No `offline_access`, no Google/Apple API
  calls after sign-in, no contacts/calendar/drive access.
- Do not store provider access or refresh tokens; only the stable subject,
  email metadata and timestamps are kept (the local session token remains the
  only credential).
- No implicit or hybrid flows, no client-side token handling, no hosted auth
  vendor.

### Architecture

```text
Browser ──click──▶ Next.js BFF /api/auth/oauth/{provider}/start
                       │ POST /v1/auth/oauth/{provider}/start
                       ▼
                  Python API: create one-time state (+nonce, PKCE verifier for Google)
                       │ returns provider authorize URL
                       ▼
Browser ──redirect──▶ Google / Apple consent screen
                       │ redirect (Google: GET query; Apple: POST form_post)
                       ▼
Next.js BFF /api/auth/oauth/{provider}/callback
                       │ POST /v1/auth/oauth/{provider}/callback {code, state}
                       ▼
Python API: consume state, exchange code (client secret / Apple ES256 JWT),
validate ID token via provider JWKS, resolve/link user, create session token
                       │ {access_token, expires_in, user}
                       ▼
Next.js BFF sets httpOnly sb_session cookie and redirects to /app
```

- Provider secrets stay in the **API** environment (never in the browser and
  not needed by the web runtime). The BFF only forwards the one-time `code`
  and `state` and sets the same `sb_session` cookie used by local login
  (`apps/web/src/app/api/auth/local/[action]/route.ts`).
- `GET /v1/auth/options` gains `oauth: {google: bool, apple: bool}` so the
  pages render only configured providers.
- The existing `AUTH_MODE=local` remains the only production mode; `dev` stays
  test-only.

### Provider configuration

#### Google (OpenID Connect)

1. In Google Cloud Console create a project (or reuse one), configure the
   OAuth consent screen (app name, support email, privacy/terms URLs, test
   users while unverified), and add scopes `openid`, `email`, `profile`.
2. Create an **OAuth client ID** of type **Web application**. Add authorized
   redirect URIs for every environment, for example:
   - `https://sb-test.kerkhoff.es/api/auth/oauth/google/callback`
   - `https://<production-host>/api/auth/oauth/google/callback`
   Add authorized JavaScript origins only if Google Identity Services is used
   for a one-tap button; the redirect flow does not need them.
3. Verify against the published discovery document
   `https://accounts.google.com/.well-known/openid-configuration`:
   - authorization: `https://accounts.google.com/o/oauth2/v2/auth`
   - token: `https://oauth2.googleapis.com/token`
   - keys: `https://www.googleapis.com/oauth2/v3/certs`
   - issuer: `https://accounts.google.com` (accept `accounts.google.com`
     only as documented by Google), PKCE `S256` supported.
4. Request `scope=openid email profile`, `response_type=code`,
   `code_challenge`/`code_challenge_method=S256`, `state` and `nonce`.
   Exchange the code server-side with `client_id`, `client_secret`, `code`,
   `redirect_uri` and `code_verifier`. Validate the `id_token`: RS256
   signature via cached JWKS, `iss`, `aud` = client ID, `exp`, `iat`, and
   `nonce` equal to the one stored with the state. Normalize
   `email_verified` (boolean) and read `sub` (stable subject), `email`,
   `name`, `picture`.
5. Secrets: `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`.

#### Apple (Sign in with Apple)

1. Requires an Apple Developer Program membership (currently $99/year, paid
   by the project owner). In the Apple Developer portal register an **App ID**
   with the Sign in with Apple capability and a **Services ID** for the web
   (for example `es.kerkhoff.secondbrain.web`); configure the primary domain
   and return URL(s) for every environment:
   - `https://sb-test.kerkhoff.es/api/auth/oauth/apple/callback`
   - `https://<production-host>/api/auth/oauth/apple/callback`
   Complete Apple's domain verification requirement (serve the association
   file Apple provides over HTTPS at the location it specifies) before Apple
   accepts the return URL.
2. Create a **Key** (`.p8`, Sign in with Apple enabled) and note the
   **Key ID** and **Team ID**. The `client_secret` is a short-lived **ES256
   JWT** signed with that key:
   - header `alg=ES256`, `kid=<Key ID>`
   - claims `iss=<Team ID>`, `iat`, `exp` (Apple allows up to 6 months; cache
     for no more than a few hours or a day and rotate), `aud=https://appleid.apple.com`,
     `sub=<Services ID>`.
3. Verify against `https://appleid.apple.com/.well-known/openid-configuration`:
   - authorization: `https://appleid.apple.com/auth/authorize`
   - token: `https://appleid.apple.com/auth/token`
   - keys: `https://appleid.apple.com/auth/keys`
   - issuer: `https://appleid.apple.com`; token signing `RS256`; client auth
     `client_secret_post` only; **no PKCE** listed, so rely on one-time
     server-side state + nonce and the confidential client secret.
4. Authorization request uses `response_type=code`,
   `scope=openid name email`, **`response_mode=form_post`** (required when
   requesting name/email). Apple then POSTs `code`, `state` and
   `id_token`/`user` form fields to the redirect URI; the BFF callback route
   must handle both GET and POST, and CSRF must not depend on a SameSite=Lax
   cookie being sent on the cross-site POST. Store state server-side and
   consume it once; a signed `SameSite=None; Secure` state cookie is an
   equivalent alternative.
5. Validate the ID token with Apple's keys (`iss`, `aud` = Services ID,
   `exp`, `nonce`). Handle Apple quirks:
   - `name` is only returned in the first authorization response (the `user`
     JSON payload), never in later ID tokens; capture and store it on first
     sign-up, otherwise fall back to the email local part.
   - `email` may be omitted on later sign-ins; store the email from the first
     successful sign-in on `user_identities.provider_email`.
   - Hidden-email users get a private relay address
     `<random>@privaterelay.appleid.com`; treat it as an ordinary verified
     email for this app, flag `is_private_email`, and never require the real
     address.
   - In Apple ID tokens, `email_verified` and `is_private_email` can be
     strings (`"true"`) or booleans; normalize before storing.
6. Consider implementing token revocation (`https://appleid.apple.com/auth/revoke`)
   when a user disconnects Apple; it needs the stored access/refresh token,
   which this design otherwise does not keep — either skip revocation (the
   local link is what we drop) or store the token encrypted only for this
   purpose. Decide before implementation.
7. Secrets: `APPLE_OAUTH_CLIENT_ID` (Services ID),
   `APPLE_OAUTH_TEAM_ID`, `APPLE_OAUTH_KEY_ID`, `APPLE_OAUTH_PRIVATE_KEY`
   (PEM, escaped newlines allowed).
8. App Store note: if the Capacitor iOS app offers Google sign-in, Apple's
   guidelines also require an equivalent privacy-preserving Apple sign-in
   option; this feature satisfies that for the wrapper app.

### Secrets and deployment

- Add provider settings to `services/api/app/config.py` (all optional; a
  provider is enabled only when its settings are present):
  `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`,
  `APPLE_OAUTH_CLIENT_ID`, `APPLE_OAUTH_TEAM_ID`, `APPLE_OAUTH_KEY_ID`,
  `APPLE_OAUTH_PRIVATE_KEY`.
- Store them in a sealed secret (for example `secondbrain-oauth` in
  `fleet/secondbrain-test`, or add the keys to `secondbrain-accounts`) and
  inject them into the API deployment only. Never commit real values; docs
  and examples use placeholders.
- Add the provider endpoints to the deployment outbound allowlist (Google
  OAuth/token/JWKS hosts, `appleid.apple.com`) and document the redirect URIs
  in `docs/deployment.md`.

### Data model (migration `0017_oauth_identities` when implemented)

Global (non-tenant) identity tables, like `users` and `email_tokens`; no
tenant RLS change.

| Table | Key columns | Notes |
| --- | --- | --- |
| `user_identities` | `id`, `user_id` FK `users` cascade, `provider` (`google`, `apple`), `provider_subject`, `provider_email`, `email_verified`, `is_private_email`, `created_at`, `last_login_at` | Unique `(provider, provider_subject)` maps a provider account to exactly one local user; unique `(user_id, provider)` keeps at most one identity per provider per user. Subject is the stable key, never the email. |
| `oauth_states` | `id`, `provider`, `state_hash` unique, `nonce`, `code_verifier_encrypted`, `mode` (`sign_in`, `link`), `user_id` nullable (set for link mode), `redirect_uri`, `created_at`, `expires_at`, `consumed_at` | Short-lived (10 minutes), single-use; rows are deleted after use or by a periodic cleanup. State is stored hashed. |

- `users.password_hash` is already nullable. Social-only accounts have
  `password_hash = NULL` and can set a password later through the existing
  forgot-password flow (which creates a reset token for the email); password
  login for a NULL hash must fail as invalid credentials.
- New social users get the same personal workspace and owner membership as
  `POST /v1/auth/register` creates; reuse that helper rather than duplicating
  workspace creation.

### Provider flow and identity resolution

1. **Start.** `POST /v1/auth/oauth/{provider}/start` validates the provider
   is enabled and signup is allowed (for new users), creates a one-time state
   (random 256-bit, stored hashed), nonce and, for Google, a PKCE verifier;
   returns the provider authorize URL. The BFF route
   `GET /api/auth/oauth/{provider}/start` redirects the browser to it.
2. **Callback.** The BFF `GET`/`POST /api/auth/oauth/{provider}/callback`
   forwards `code`, `state` (and nothing else) to
   `POST /v1/auth/oauth/{provider}/callback`. The API consumes the state row
   atomically (unexpired, unconsumed), exchanges the code server-side, and
   validates the ID token (signature via cached JWKS, `iss`, `aud`, `exp`,
   `iat`, `nonce`). Any failure returns a problem with a stable code
   (`oauth-not-configured`, `oauth-state-invalid`, `oauth-exchange-failed`,
   `oauth-email-unverified`).
3. **Resolve identity.**
   - Existing `(provider, provider_subject)` → sign in that local user and
     update `last_login_at`.
   - No identity and no user with the provider email → if
     `LOCAL_ALLOW_SIGNUP` is true, create the local user (verified when the
     provider asserts a verified email; `display_name` from the provider or
     Apple first-time name, never from the token's unverified fields),
     create the personal workspace and owner membership, insert the identity,
     audit `user.registered` with `{"method": provider}`; if signup is
     disabled, reject with `403 signup-disabled`.
   - No identity but a local user already has that email:
     - Provider asserts `email_verified` **and** the local user's
       `email_verified_at` is set → link automatically to that user, insert
       the identity, audit `user.oauth_identity_linked`, and sign in.
     - Local user exists but is unverified, or provider email is unverified →
       do **not** link or create a duplicate; return
       `409 account-link-required` telling the user to sign in with their
       existing password and link Google/Apple from Settings.
   - Provider returns no email → reject with `oauth-email-unverified` (unless
     an existing identity is matched by subject, which still signs in).
   - The signed-in user can start `mode=link` from Settings → Sign-in
     methods with `user_id` bound into the state row; linking rejects if that
     provider is already linked to another account
     (`409 identity-already-linked`).
4. **Session.** The API issues the standard session token; the BFF sets the
   same httpOnly, SameSite=Lax, Secure `sb_session` cookie as password login
   and redirects to `/app` (or the original safe relative `return_to`).
   Sessions, workspace switching and the API auth path are unchanged.

### Sign-in methods management

- Settings → Sign-in methods lists connected providers, linked email and
  status, with **Connect Google / Connect Apple** and **Disconnect** actions.
- Disconnecting is allowed only when another sign-in method remains (a
  password hash or another linked identity); otherwise return
  `409 last-sign-in-method` and explain how to set a password first.
- Social-only users can use **Forgot password** to set a password; once set,
  they can sign in either way.
- Viewers/members manage only their own identities; operators do not see
  provider subjects in tenant views (account metadata stays in the user
  record and audit log).

### UI and localization

- Components: extend `apps/web/src/components/local-auth.tsx` and the
  `/sign-in`, `/sign-up` pages with provider buttons and a divider; add a
  Settings panel component; all strings go to the ten message catalogues
  (`editor.`/`auth.*` keys such as `auth.continueWithGoogle`,
  `auth.continueWithApple`, `auth.oauthCallbackFailed`,
  `auth.oauthAccountLinkRequired`, `auth.signInMethods`).
- Apple button follows Apple's Human Interface Guidelines (official label
  "Sign in with Apple", approved styling); Google uses the Google sign-in
  branding guidelines. Buttons are hidden when the provider is not
  configured.
- Cancelling at the provider returns to `/sign-in?oauth=cancelled` with a
  neutral message, not an error.

### Privacy, legal and audit

- Google and Apple become authentication subprocessors/data recipients:
  update the privacy policy, subprocessor list and legal content in all ten
  languages when implemented, and mention Apple's private relay email.
- Store only subject, provider email, verification/relay flags and
  timestamps. No provider tokens (unless Apple revocation is chosen; then
  encrypt them like other BYO secrets, write-only and excluded from exports).
- Account deletion removes `user_identities` rows and `oauth_states`; exports
  never include provider subjects.
- Audit events: `user.registered` with method (or `user.oauth_registered`),
  `user.oauth_login` on successful social sign-in,
  `user.oauth_identity_linked`, `user.oauth_identity_unlinked`; record
  provider and user id, never tokens or full callback payloads.
- Rate-limit start/callback per IP and user; state rows are capped and
  expire; logs never include codes, tokens, nonces or state values.

### Testing and gates when implemented

- Backend tests with a fake OIDC provider (discovery/JWKS/token fixtures):
  happy-path register/sign-in for Google and Apple including Apple
  `form_post`; ID-token validation failures (bad signature, issuer,
  audience, expiry, nonce); state replay, expiry and cross-provider state;
  PKCE mismatch for Google; Apple first-time name capture and missing email
  on later logins; private relay email flag; unverified email and
  account-link-required paths; auto-link only for verified local accounts;
  signup disabled; linking/unlinking and last-sign-in-method protection;
  password reset for social-only users; session cookie flow; audit rows.
- Tenant isolation: identities are global; workspace creation on first social
  signup is checked like normal registration, and tenant data remains
  inaccessible without membership.
- Web tests: provider buttons appear only when configured; start/callback
  BFF routes set the cookie and handle GET + Apple POST; error/cancel states;
  Settings link/unlink; ten-locale parity; axe accessibility.
- Live verification on `secondbrain-test` with a Google test OAuth client
  and an Apple sandbox/Services ID once the owner provides credentials;
  production requires validated consent/branding and Apple's domain
  verification.

### Open questions for this feature

- Auto-link to an existing **verified** local account versus always requiring
  an explicit Settings link (the design above allows the safe verified-email
  auto-link; confirm before implementation).
- Whether to request the user's name from Google (`profile` scope) or only
  email; Apple name arrives only on first authorization regardless.
- Whether to implement Apple token revocation (requires storing tokens) or
  simply drop the local link on disconnect.
- Whether operators can disable social sign-in per workspace/globally, or it
  is deployment-wide only.
- Whether to add a Google One Tap / Apple JS button later; the redirect flow
  is the baseline.
- Ownership of the Apple Developer account and its annual fee; Google Cloud
  project ownership and OAuth verification timeline if the app is public.
