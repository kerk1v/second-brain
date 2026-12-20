# 0036 — Phase 5 AI assistant: scope, orchestration, providers, history and limits

- Status: Accepted decisions; implementation not started
- Date: 2026-12-20
- Deciders: repository owner (kerk1v)

## Context

Phase 5 is the bring-your-own AI layer (ADR [0005](0005-byo-ai-usage-ledger.md)):
optional chat/reasoning over the user's own notes with user- or tenant-supplied
provider credentials, no project AI keys, explicit user triggers and a usage
ledger. Phase 4 already delivered the provider registry (OpenAI, Anthropic,
DeepSeek), encrypted credentials, usage ledger, currency catalog and optional
budgets, plus local CPU embeddings and reranking (ADRs 0029, 0030). The
remaining open questions for Phase 5 were Q10 (orchestration split), Q27
(provider expansion and custom endpoints), the first feature scope, context
source, default cost controls and conversation history.

## Decisions

- **Orchestration (Q10): Next.js BFF streams, Python retrieves.** The web BFF
  route handler uses the Vercel AI SDK to stream tokens to the browser. The
  Python API builds the cited context (existing hybrid retrieval with local
  query embedding, reranker when enabled and FTS fallback), resolves the
  requesting user/tenant provider credentials and records usage (tokens,
  provider/model/reasoning, price snapshot, estimated cost). No AI requests,
  credentials or retrieval happen in the browser, and no project-owned AI
  credentials exist.
- **Providers (Q27): add more presets; no custom base URLs.** Keep OpenAI,
  Anthropic and DeepSeek and add presets for Google (Gemini), Mistral and
  OpenRouter as capability-driven chat/reasoning providers with model and
  reasoning capability metadata and usage metadata. Providers remain
  server-side presets; tenant-supplied arbitrary OpenAI-compatible base URLs
  are not added. Capabilities and model lists are verified against each
  provider's documentation at implementation time.
- **First release scope: full assistant with actions.** Build
  ask-your-workspace with citations, summaries, and suggestions for title,
  tags, links and next steps, plus a chat assistant that can propose and
  apply changes to notes. Every write action (create note, edit content,
  apply suggestion) requires explicit user confirmation showing the target
  note and the change before it is applied. Actions run through the existing
  tenant-scoped document APIs, never as direct AI writes, and every call is
  triggered explicitly by the user; AI remains disabled unless configured
  and enabled.
- **Context: whole workspace via hybrid search.** Requests retrieve from notes
  the requesting user is permitted to read in the workspace using the
  existing search pipeline (local embeddings + reranker when enabled, FTS
  fallback), with a bounded top-N context, citations back to the source
  notes, and no note content beyond the retrieved context sent to the
  provider. Answers are scoped to the active workspace only.
- **Cost controls: optional budgets, no default cap, per-user rate limit.**
  Budgets stay unset by default; when a user or tenant sets one, the existing
  soft warning applies at the configured percentage (default 80%) and a hard
  block at 100%. Add a per-user AI request rate limit of 20 requests per
  minute. Cost and token usage remain visible in the usage view.
- **History: persist per-user threads server-side.** Persist AI conversations
  per user in tenant-scoped PostgreSQL tables with forced RLS so they follow
  the user across devices. Threads are included in workspace/user export and
  workspace purge, and can be deleted by their owner (subject to ADR 0004
  unlimited retention). The usage ledger keeps metadata and cost only. The
  provider disclosure UX and legal wording (Q26) remain open; the default is
  provider metadata and links in settings plus a first-use notice that note
  content is sent to the chosen provider.

## Consequences

- Phase 5 grows beyond the original minimal scope: it adds three provider
  presets, a chat assistant with confirmed write actions, and server-side
  conversation storage (new tenant-scoped tables, migration with RLS, export
  and purge coverage).
- Streaming stays in the Next.js layer while tenancy, retrieval and usage
  accounting stay in Python; both layers need tenant-scoped tests and a
  contract for the context/usage endpoints.
- Confirmed write actions reuse document APIs, so version history, links,
  search indexing and realtime updates behave as normal user edits.
- Cost exposure stays opt-in: no default cap, but the rate limit and visible
  usage ledger bound accidental bursts; users can set budgets at any time.
- The remaining Phase 5 open item is Q26 (disclosure/legal wording).

## Verification

Decisions only; no code is implemented by this ADR. Implementation must add
tests for streaming orchestration, citation accuracy and tenant isolation,
write-action confirmation, provider presets, thread storage/RLS and export/
purge, budget soft/hard enforcement, rate limiting and redaction of content
and credentials from logs/telemetry.
