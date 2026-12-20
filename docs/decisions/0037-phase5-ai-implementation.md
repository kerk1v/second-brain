# 0037 — Phase 5 AI assistant implementation

- Status: Accepted; implemented and deployed to the test cluster
- Date: 2026-12-20
- Deciders: repository owner (kerk1v)

## Context

ADR [0036](0036-phase5-ai-scope-and-orchestration.md) recorded the Phase 5
decisions: Next.js BFF streaming with the Vercel AI SDK, Python retrieval and
credential resolution, extra provider presets (Google, Mistral, OpenRouter),
a full assistant with citations, summaries, suggestions and confirmed note
actions, whole-workspace hybrid retrieval, optional budgets plus a 20/min
rate limit, and per-user server-side conversation threads. This ADR records
how that was implemented.

## Implementation

### Providers and pricing

- `app/ai/registry.py` registers Google (Gemini 2.5 Pro/Flash), Mistral
  (mistral-large-latest, mistral-medium-latest, magistral-medium-latest) and
  OpenRouter (openrouter/auto, openai/gpt-4.1, anthropic/claude-sonnet-4.5)
  alongside OpenAI, Anthropic and DeepSeek. All are chat/reasoning presets
  with capability-verified metadata; no custom base URLs exist.
- `app/ai/adapters.py` lists and verifies credentials for all six external
  providers (Google uses `x-goog-api-key` and its `models[]` payload;
  OpenRouter sends `x-title`).
- `app/ai/model_pricing.json` has USD chat price entries for every registered
  chat model so the ledger can snapshot prices; local embedding/rerank entries
  remain zero-cost.

### Data model (migration `0008_phase5`)

- `ai_workspace_settings`: `assistant_enabled` (default false),
  `default_provider`, `default_model`, `default_reasoning_effort`.
- `ai_user_settings`: `default_provider`, `default_model`,
  `default_reasoning_effort`, `assistant_opt_out` (default false).
- New RLS-forced tenant tables: `ai_threads`, `ai_messages`,
  `ai_pending_actions`, `ai_stream_sessions`, with `(tenant_id, ...)` keys,
  cascade FKs from `ai_threads`, indexes and `secondbrain_app` grants. The
  schema guard and export tests include them.

### Public API (`/v1/workspaces/{tenant}/ai`)

- `GET/POST /threads`, `GET/DELETE /threads/{id}`: per-user threads, soft
  delete, 404 for other users in the same workspace.
- `POST /assistant/context` (member+): requires the workspace assistant switch
  and no personal opt-out; resolves provider/model/reasoning with precedence
  request > user default > workspace default > first configured provider (no
  silent fallback to another provider) and validates against the registry and
  price catalog; resolves the tenant credential or the caller's personal
  credential when allowed; checks the monthly budget for that credential
  scope; enforces `ai_assistant_rate_per_minute` (default 20) per user by
  counting stream sessions in the last 60 seconds. Retrieves context:
  ask/chat uses the existing hybrid search endpoint (FTS fallback) up to
  `ai_assistant_context_notes` (default 8) notes truncated to
  `ai_assistant_context_chars` (default 1500) each; summarize/suggest uses the
  selected live note (or a supplied selection) truncated to 8000 chars.
  Context is wrapped in `<notes>` blocks with citation markers and the system
  prompt marks it as untrusted data. Records the user message with citations
  and creates an expiring one-time `ai_stream_sessions` row; the response
  contains citations and budget state but never any credential.
- `POST /internal/ai/tenants/{tenant}/stream/{request_id}` (internal, not
  proxied by the web BFF): requires `x-assistant-service-token` equal to
  `ASSISTANT_SERVICE_TOKEN`; consumes the session once before expiry, decrypts
  the credential server-side and returns provider, model, reasoning effort,
  base URL, API key, messages and max output tokens for the streaming layer.
  Missing token configuration returns 503; invalid token 401; reused or
  completed sessions 409; expired sessions 410.
- `POST /assistant/complete`: member+, owning user only, idempotent. Records
  an `ai_usage` row per completed request (feature `assistant`; provider,
  model, reasoning effort, credential scope/config id, reported tokens or
  estimated tokens marked `usage_is_estimated`, price snapshot, estimated
  cost, latency, status), marks the session completed, stores the assistant
  message with citations and parses:
  - `secondbrain-suggestions` blocks (or whole-text JSON) for suggest mode:
    title, tags, links, next steps become a pending `apply_suggestions` action
    whose preview lists the title change, tags to add, and preview-only links
    and next steps;
  - `secondbrain-action` blocks in chat mode: `create_note` (title and plain
    text content) or `update_note` (target document, optional new title and
    plain text content) become pending actions with previews containing the
    target title, before/after previews and content-changed flags.
  The action block is stripped from the displayed message text. Error or
  cancelled completions record usage with that status and create no assistant
  message or actions; when the provider reported no usage they are recorded
  with zero tokens and zero cost.
- `POST /actions/{id}/confirm` and `/cancel`: owning user only (member+).
  Confirm applies the change inside one tenant transaction using the same
  document helpers as normal edits: create inserts a v2 ProseMirror document
  from plain text in Inbox, snapshot version 1 with source `ai_confirm`,
  syncs wiki links and queues `document.changed`; update bumps the version,
  snapshots `ai_confirm`, re-syncs links, resolves renamed links and queues
  `document.changed`; apply_suggestions applies the suggested title and adds
  the suggested tags (links and next steps stay preview-only). The action is
  marked applied with the resulting document id; resolving twice returns 409.
  Cancel marks it cancelled and changes nothing.

### Streaming BFF (`apps/web/src/app/api/assistant/route.ts`)

- The Next.js route authenticates the browser, calls the context endpoint with
  the user's bearer token, calls the internal broker with the service token,
  constructs the provider model with the Vercel AI SDK provider packages
  (`@ai-sdk/openai`, `@ai-sdk/anthropic`, `@ai-sdk/google`,
  `@ai-sdk/mistral`, `@ai-sdk/openai-compatible` for DeepSeek and
  OpenRouter), and streams plain text with `streamText` and
  `maxOutputTokens` from the session. Reasoning options are mapped per
  provider (`reasoningEffort`, Anthropic thinking budgets, Google
  `thinkingConfig`, Mistral reasoning effort, OpenAI-compatible
  `reasoningEffort`). Response headers carry request, thread, provider and
  model identifiers but never credentials.
- `onFinish` posts reported usage (or zero tokens so Python estimates) to
  `/assistant/complete` exactly once; `onError` and `onAbort` record
  error/cancelled completions. Backend problem responses are relayed
  unchanged; a missing `ASSISTANT_SERVICE_TOKEN` returns 502.

### Web UI

- `/app/{workspace}/assistant` (nav "Ask AI", hidden for viewers): thread
  sidebar with new/select/delete; Ask, Chat, Summarize and Suggest modes;
  provider/model/reasoning selects driven by the provider catalog filtered to
  configured credentials; note select for summarize/suggest; streamed answer
  bubble; stored messages with citations linking to source notes and a
  provider/model caption; pending-action cards with previews and explicit
  Confirm/Cancel buttons plus an Open note link after applying; provider
  disclosure notice. Setup states explain disabled, opted-out, no-provider
  and viewer cases and link to Settings → AI.
- Settings → AI: enable/disable assistant, workspace default
  provider/model/reasoning, per-user default provider/model/reasoning,
  per-user opt-out and monthly budget. Usage cards already break down requests,
  tokens and cost by feature and model (assistant calls appear under feature
  `assistant`).

### Export and privacy

- Workspace export includes `ai_threads` (with messages and pending actions)
  and `ai_usage` metadata; owner/admin get all workspace threads and usage,
  members get only their own. No credential material or API keys are exported.
- Prompts, note text and model outputs are never logged; the ledger stores
  token/cost metadata only, never content. Provider credentials stay encrypted
  at rest and are decrypted only in the broker path.

## Consequences and limits

- The AI assistant works only after an owner/admin enables it, a provider
  credential is configured, and a user sends an explicit message; with these
  missing, the rest of the product is unaffected.
- External calls were verified with fake HTTP transports and unit tests for
  routing, broker, completion, actions and BFF streaming; live provider calls
  require a real user-provided key, which this environment does not have.
- The `links` and `next_steps` suggestions are preview-only and not written
  by `apply_suggestions`; applying them would need follow-up UI.
- No TTS/voice, no background AI, no AI graph extraction; graph extraction
  remains future work. Budget tier defaults before launch remain a Phase 6
  decision.
- `ASSISTANT_SERVICE_TOKEN` is a new shared secret between API and web
  (sealed as its own SealedSecret in the test deployment); rotation requires
  updating both deployments.

## Verification

- Backend: `ruff check app tests migrations` clean; full pytest 132 passed,
  including 13 new Phase 5 test functions (4 provider presets/pricing/
  adapters, 2 schema/settings validation, 7 assistant context/broker/
  completion/usage/actions/export/tenant isolation).
- Web: `tsc --noEmit` clean, `eslint` clean, vitest 25 files/116 tests
  (provider helpers, BFF route streaming/finalisation, assistant view,
  settings UI), production build includes `/api/assistant` and
  `/app/[workspace]/assistant`.
- Live on `secondbrain-test`: migration 0008 applied, assistant disabled by
  default, settings toggle and defaults persist, a fake provider credential is
  rejected with configured error paths, and the assistant page renders the
  setup state; streaming requires a real provider key.
