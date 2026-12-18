# 0027 — AI price catalog in USD and optional soft/hard budgets

- Status: Accepted
- Date: 2026-12-18
- Deciders: repository owner (kerk1v)

## Context

Open question Q28 asked how the AI price catalog is maintained, which
currency to use and what budget defaults apply. Phase 4 introduces metered
embedding and reranking calls, so cost estimation and budget enforcement are
needed now; chat features follow in Phase 5.

## Options considered

1. Operator-maintained versioned JSON price catalog in the repository, USD,
   with optional soft/hard budgets.
2. Catalog now, budget enforcement in Phase 5.
3. EUR catalog.
4. Tokens only, no price estimates.

## Decision

- **Price catalog:** an operator-maintained, versioned JSON catalog in the
  repository, in **USD**, with effective dates. It stores input, output,
  cached-input and (where applicable) reasoning prices per million tokens
  for each provider/model. Updates create a new catalog version; historical
  ledger rows keep the price snapshot they used.
- **Usage ledger:** every embedding/rerank/chat/suggestion/extraction
  provider call writes an `ai_usage` row with tokens from provider usage
  metadata (or a flagged estimate), provider/model, feature, credential
  scope/source, latency/status, `price_version`, price snapshot, currency
  and estimated cost. Prompt and response text are never stored. Costs are
  estimates; actual billing happens on the credential owner's provider
  account.
- **Budgets:** optional monthly budgets can be set per user and per tenant.
  Approaching a budget shows a soft warning (default at 80% of the
  configured amount, configurable) before and during actions; a hard cap,
  when configured, blocks further calls with a clear error. With no cap set,
  usage is still recorded and visible. Budget state is visible in usage
  views; owners/admins see workspace aggregate usage, users see their own.
- **Defaults:** no default hard cap is enabled until an owner/admin or user
  configures one; the catalog and UI state that amounts are estimates in
  USD. Tier-specific default values remain a plan/configuration concern
  before launch.

## Consequences

- The price catalog is code-reviewed data with tests; provider price changes
  do not rewrite history.
- Embedding backfill and rerank actions can estimate cost before running and
  respect budgets; provider outage/budget exhaustion degrades to FTS/RRF.
- Cost estimates are advisory because provider invoices can differ; the UI
  must label them as estimates.

## Verification

- Tests for price lookup by provider/model/effective date, price snapshot
  stability, token/cost calculation and estimated flags.
- Budget tests: soft warning threshold, hard-cap rejection with clear error,
  per-user vs per-tenant aggregation and personal usage privacy.
- Ledger tests assert no prompt/response content and all Phase 4 call types
  (embedding, rerank) produce usage rows.
