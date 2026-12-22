# AGENTS.md

Guidance for AI coding agents and human contributors working in this
repository. It applies to the whole repository.

## Project status

**Phases 1–4 are implemented and deployed to the test cluster.**
The repository contains the Python API, Temporal worker, Next.js app,
self-hosted Hocuspocus/Yjs realtime server (`services/realtime`), local
Compose stack, CI and the `secondbrain-test` Fleet bundle. Phase 4 delivered
the BYO provider registry/credentials, opt-in embeddings and hybrid search,
reranking, usage ledger/budgets, Meilisearch projection and the Cytoscape
graph (ADRs 0023–0028). ADRs [0029](docs/decisions/0029-local-embeddings-e5-small.md)
and [0030](docs/decisions/0030-local-reranker-ms-marco-minilm.md) make
embeddings (`intfloat/multilingual-e5-small`, 384 dims) and reranking
(`ms-marco-MiniLM-L-6-v2`) local CPU only; there are no external embedding or
rerank providers, and external providers are chat/reasoning only. Do not
implement Phase 5+ chat/AI assistant features until explicitly approved.

When implementation of a phase does begin, the rules below are binding from
the first commit.

## Hard rules

### 1. Test-driven development (TDD)

- Write the failing test first, then the smallest implementation that makes it
  pass, then refactor with the tests green.
- Commit the test and the code together in the same chunk. A commit that adds
  behavior without a test is incomplete.
- Every bug fix starts with a regression test that fails on the current code.
- Tests must assert behavior and tenant boundaries, not implementation
  details. No skipped or commented-out tests on `main`.
- Never weaken, delete or bypass a failing test to make a change land. Fix the
  code or stop and report.
- Multi-tenant code additionally needs tests proving a second tenant cannot
  read, write, search, stream, attach to or run jobs against the first
  tenant's data (see [docs/testing.md](docs/testing.md)).
- AI is bring-your-own (ADR [0005](docs/decisions/0005-byo-ai-usage-ledger.md)):
  never add project-owned AI provider keys, embedded models or fallback AI
  credentials. AI calls require a user/tenant provider configuration and an
  explicit user action or explicit feature opt-in, must use the minimum
  context, and must write an `ai_usage` ledger row (tokens and estimated
  cost). Use AI sparingly; no automatic AI on save/capture/search/background
  unless explicitly enabled.
- Run the relevant checks and read their output before claiming a chunk is
  done. Report the exact commands run and any failures verbatim.

### 2. Commit after each work chunk, with a detailed message

Finish each coherent unit of work with a commit. Do not leave a working tree
dirty across chunks, and do not bundle unrelated changes into one commit.

Commit message format:

```text
<type>(<scope>): <short imperative summary>

What changed:
- <file or area>: <change>

Why:
- <problem or requirement this addresses>

How verified:
- <exact commands run and their result>

Notes:
- <risks, follow-ups, open decisions touched>
```

- Subject: imperative mood, one line, no trailing period.
- Types: `docs`, `feat`, `fix`, `test`, `refactor`, `chore`, `infra`.
- The body is mandatory even for small changes. State what changed, why, how
  it was verified, and anything left open.
- Stage only files that belong to the chunk. Inspect `git status` and
  `git diff --staged` before committing.
- Never commit secrets, tokens, `.env` files, real user data or credentials.
- Never force-push or rewrite history on a shared branch.

### 3. Respect the design before implementation

- Read [README.md](README.md) and the relevant document under `docs/` before
  changing anything.
- Decisions marked **Proposed** in the docs are not permission to choose a
  winner. If a task depends on an item in
  [docs/open-questions.md](docs/open-questions.md), stop and ask, or record an
  ADR as **Proposed** without implementing the choice.
- When a behavior or design changes, update the matching doc in the same
  chunk. Keep the docs index in `README.md` current.
- Docs must be honest about status: design-only content says so; planned
  layouts are labelled planned; nothing claims to exist before it does.

### 4. Multi-tenancy invariants

Every feature must preserve these from its first line of code:

- Every tenant-owned table has a non-null `tenant_id` and composite keys,
  indexes and foreign keys that include it.
- PostgreSQL row-level security (RLS) is enabled and forced on every
  tenant-owned table. Application queries run with a transaction-local
  `app.tenant_id` set from the authenticated membership — never from a
  client-supplied tenant identifier.
- The API, workers, search projection, vector queries, object-storage keys,
  realtime room names, AI context building and job payloads are all scoped
  to the tenant.
- No query path uses a role that bypasses RLS. Migrations may run as owner;
  runtime must not.
- Cross-tenant access is tested as a denial, not assumed.

### 5. ADHD-friendly and accessible by default

- Every user-facing feature must work with keyboard only, show visible focus,
  respect `prefers-reduced-motion`, meet WCAG 2.2 AA contrast and target
  sizes, and avoid color-only meaning.
- Never add shame-based or attention-capturing patterns: no guilt streaks, no
  punishing overdue counters, no autoplay, no infinite scroll as the default,
  no surprise notifications.
- Capture flows must stay fast and low-friction. Measure against the budgets
  in [docs/adhd-friendly.md](docs/adhd-friendly.md) and test the critical
  path.
- State must be visible: saving, saved, offline, queued, failed and retry
  states are explicit in the UI and covered by tests.

### 6. Security and secrets

- Never commit API keys, SMTP passwords, database URLs, S3 credentials,
  realtime provider keys or AI provider keys. Examples use placeholders only.
  User/tenant AI provider credentials are encrypted server-side, write-only
  through the API, excluded from exports, and never logged.
- Do not log note content, prompts, attachment contents or tokens. See
  [docs/observability.md](docs/observability.md) for allowed attributes.
- External AI, search or realtime services receive only the minimum data
  described in [docs/security-privacy.md](docs/security-privacy.md).

### 7. Documentation style

- Write for an engineer or operator who has to build and run the system.
  State the decision, then the reason. Plain sentences and short lists.
- Mark proposals clearly. Link to the relevant doc instead of duplicating
  detail.
- Keep claims about external libraries and services verifiable; check
  versions and behavior when implementing rather than trusting a doc
  written during design.

## Where things are

- [README.md](README.md) — concept, status, tech stack, documentation index.
- [docs/architecture.md](docs/architecture.md) — component boundaries and the
  planned repository layout.
- [docs/open-questions.md](docs/open-questions.md) — unresolved choices.
- [docs/roadmap.md](docs/roadmap.md) — phase order and exit criteria.
- [docs/testing.md](docs/testing.md) — test layers and required gates.
- [docs/decisions/README.md](docs/decisions/README.md) — how to record an ADR.

## Before you commit

1. Confirm the change belongs to the current phase and scope.
2. Confirm tests were written first and pass (once the implementation phase
   exists); for docs-only changes, check links and factual status claims.
3. Confirm tenant isolation and ADHD/accessibility requirements for the chunk.
4. Review `git diff` and `git status`; stage only this chunk.
5. Write the detailed commit message described above and commit.
6. Report in the reply: what changed, how it was verified, what remains.
