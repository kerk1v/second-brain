# 0005 — Bring-your-own AI providers with usage ledger

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

AI is an optional enhancement, not a core dependency. Search, capture, editing
and attachment handling must work without it. The product should not ship
project-owned AI credentials or embedded models, and users/tenants should
control which provider, account, model and reasoning effort are used. Because
provider usage is billed to the credential owner, the system must use AI
sparingly and keep a transparent tally of consumption and estimated price.

Open questions touched: Q8, Q9, Q10 and Q26.

## Options considered

1. Project-provided AI key with metered resale — simple onboarding, but makes
   the project liable for provider costs and embeds a vendor relationship in
   the product.
2. Bring-your-own (BYO) provider configuration only at deployment level —
   works for self-hosting, but not for a multi-tenant SaaS where each user or
   workspace may use their own accounts.
3. BYO provider configuration at tenant and user level, with an explicit
   provider registry, model/reasoning selection, sparing-use defaults and a
   usage ledger — matches SaaS multi-tenancy, keeps provider cost with the
   credential owner and gives users control.

## Decision

Adopt option 3.

### No embedded AI or project-owned credentials

- The project does not bundle models, provider accounts or fallback AI API
  keys for any environment. There is no project-paid AI path.
- AI features are disabled until a tenant or user configures a supported
  provider credential. Without one, the product uses non-AI search
  (PostgreSQL FTS) and all core workflows.
- Providers are accessed only through server-side adapters; credentials never
  reach the browser or logs.

### Supported providers and configuration levels

- Initial provider registry: **OpenAI**, **Anthropic** and **DeepSeek**;
  extensible registry design for adding common providers. Provider adapters
  declare capabilities (chat, embeddings, reranking, available models,
  reasoning support, usage metadata) and pricing metadata.
- **Tenant configuration:** owners/admins enable or disable AI for the
  workspace, optionally configure shared tenant provider credentials and
  defaults, and set tenant-level budgets/limits. Tenant credentials are
  usable by members according to workspace policy; the key itself is
  write-only and never viewable after creation. Workspace-wide background AI
  work uses only tenant credentials.
- **User configuration:** each user can configure personal provider
  credentials and personal defaults. Personal credentials are usable only by
  that user and are not visible to tenant admins. Whether personal
  credentials are allowed is a tenant policy; workspace AI can be disabled
  entirely.
- Selection precedence for a request: explicit per-request choice (only from
  providers/models the user is allowed to use) > user default > tenant
  default. No implicit fallback to another provider or account.

### Model and reasoning selection

- Once a provider credential is configured and verified, the UI lists that
  provider's supported models with capabilities from the provider registry.
  Model selection is stored as tenant/user defaults and can be overridden per
  action where the UI offers it.
- Reasoning effort/level is selectable when the selected provider/model
  supports it (for example none/minimal/low/medium/high mapped to each
  provider's parameters). Unsupported combinations are rejected server-side.
- Requests and usage rows record the provider, model and reasoning setting
  used so consumption can be attributed and explained.

### Use AI sparingly

- Defaults are conservative: AI off until configured; no automatic AI calls
  on save, capture, document open, search or background jobs unless the user
  explicitly enables a named AI-assisted feature.
- AI-assisted semantic indexing (embeddings) and reranking are opt-in and
  separately configurable; the baseline FTS path uses no AI. AI graph
  enrichment stays off by default.
- Every action is explicit, scoped to the minimum text needed, bounded in
  output, cached/deduplicated where safe (chunk content hashes), and subject
  to per-user/per-tenant rate limits and optional monthly cost budgets.
- Expensive actions show the provider/model/reasoning choice and warn when a
  configured budget is near or exceeded. Hard budgets block calls with a
  clear error.

### Usage tally and price

- Every provider call records an `ai_usage` ledger row with provider, model,
  reasoning effort, feature, token counts (input, output, cached input,
  reasoning where reported), latency/status, credential source
  (tenant/user configuration ID), price snapshot and estimated cost in the
  catalog currency. Prompt and response text are never stored in the ledger.
- A versioned model price catalog provides input, output and cached/reasoning
  prices per provider/model with effective dates. The ledger stores the
  price snapshot used so historical estimates do not change when prices
  update.
- Token counts come from provider usage metadata when present; fallback
  estimates are marked as estimated. Costs are estimates because provider
  billing can differ; the UI states that actual charges are on the
  credential owner's provider account.
- Users see their own usage (personal and allowed tenant usage); owners/admins
  see workspace aggregate usage and tenant-credential usage. Personal
  credential usage details are not exposed to admins by default.
- The ledger is included in tenant export and removed on tenant purge, with
  no note/prompt content.

## Consequences

- Provider credentials become a high-sensitivity secret class requiring
  encryption, strict authorization and isolation tests.
- Background embedding/re-ranking behavior changes from automatic to opt-in
  and budget-aware.
- The usage ledger and price catalog are required for any AI feature, not an
  afterthought; provider adapters must surface usage metadata and respect
  reasoning parameters.
- Actual provider invoices are between the credential owner and the provider;
  platform subscription tiers control platform limits/data volume and may
  impose additional usage caps, but do not pay provider bills.

## Verification

- Tests prove no AI call is made without a configured tenant or user provider
  and explicit feature enablement.
- Tests prove personal credentials are invisible/unauthorized to other users
  and tenant admins, and tenant credentials respect roles/policy.
- Tests prove model/reasoning selection validation and mapping per provider.
- Tests prove every successful/failed provider call writes the expected
  usage ledger fields and cost calculation from the versioned price catalog.
- Tests prove hard budgets block calls and that ledger contains no prompt or
  completion content.
- Redaction tests prove provider credentials and usage prompts never appear
  in logs, telemetry or exports of secrets.
