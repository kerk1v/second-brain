# 0046 — Local tag suggestions using existing embeddings

- Status: Accepted; implementation in progress
- Date: 2026-12-22
- Deciders: repository owner (kerk1v)

## Context

The owner asked for a cheap way to auto-tag notes using either local models
or external AI. The evaluation compared local embedding similarity, external
BYO-AI tag prompts and hybrid combinations. Option 1 — suggesting **existing
workspace tags** from local embeddings — was chosen: it reuses the local
`intfloat/multilingual-e5-small` model (ADR
[0029](0029-local-embeddings-e5-small.md)), adds no new model and makes no
external AI calls or cost.

## Decisions

- **Explicit action, accept/reject only.** The note editor gets a **Suggest
  tags** button for members (not viewers). Suggestions are shown as chips;
  accepting one appends the tag to the existing comma-separated tags input
  (normal save/autosave applies) and rejecting dismisses it locally. Existing
  tags are never removed, renamed or overwritten, and nothing is tagged in the
  background, on save or on capture (AGENTS.md AI/automation rule).
- **Endpoint:** `GET /v1/workspaces/{tenant}/documents/{document_id}/tag-suggestions?limit=3`
  (limit 1–10, default 3), member-only, tenant-scoped with forced RLS. The
  response lists tag id, name, cosine score, source (`centroid` or `name`),
  `degraded`, `degraded_reason` and `model`.
- **Closed vocabulary:** only existing workspace tags not already assigned to
  the note are suggested. Creating new tag names is out of scope for this
  increment.
- **Note vector:** when the note has a current embedding sync state (status
  `ok`, indexed version equals the note version), use the mean of its chunk
  embeddings for the active local model/generation. Otherwise embed
  `passage: <title>\n\n<plaintext excerpt>` on demand (title plus up to 1,600
  characters of plaintext), still with the local model only.
- **Tag vectors:** when semantic indexing is enabled, the preferred vector is
  a **centroid of the notes already carrying that tag**: each live, embedding-
  synced note contributes its mean chunk vector, and the tag centroid is the
  mean of those note vectors. Tags without a centroid (cold start, or semantic
  indexing disabled) fall back to a cached query embedding of the tag text
  `topic: <tag name>` with the local model. Cached tag-name embeddings live in
  `tag_embeddings` (migration `0014_tag_suggestions`, forced RLS), keyed by
  tenant, tag and model with a source hash so template/name changes invalidate
  the cache; deleting a tag cascades the cache row.
- **Scoring:** cosine similarity against the note vector. Thresholds are
  calibrated against the bundled local model: centroid matches `>= 0.86`,
  tag-name fallback `>= 0.815`, and only candidates within 0.025 of the best
  score are kept to drop the high baseline of unrelated tags. Results are
  sorted by score and truncated to `limit`. Thresholds are model-specific
  constants and can be retuned without API changes.
- **Metering and failure behavior:** local on-demand embedding calls record an
  `ai_usage` row with feature `tag_suggestion`, provider/credential scope
  `local`, estimated tokens and zero cost. Requests served entirely from
  cached tag vectors and current chunk embeddings write no usage row. If the
  local model is unavailable the endpoint returns 200 with `degraded: true`,
  `degraded_reason: "embedding-unavailable"` and no items (after recording an
  error usage row); the UI shows an unavailable message instead of an error.
  No external provider credential, budget or network call is involved.
- **UI strings** for the button, chips, empty/unavailable states and help icon
  are added to all ten locale catalogues.

## Consequences

- Zero external AI cost and no note content leaves the deployment; works when
  semantic search is off (via on-demand embedding) and becomes cheaper and
  more accurate when semantic indexing and tag centroids exist.
- Suggestions can only reuse the workspace's existing vocabulary; tags with
  few tagged notes are less accurate, and cold-start workspaces rely on tag
  name similarity. The owner can later add an external “new tag” action as a
  separate opt-in.
- Accepted suggestions are normal tag edits and fully reversible; rejected
  suggestions do not alter the note.
- Existing documents and tags need no backfill; tag embeddings are populated
  lazily.

## Verification

- Backend tests: local suggestion ranking and exclusion of existing tags,
  centroid preference over tag-name fallback, cache hit avoids re-embedding,
  degraded response when embeddings fail, member/viewer/tenant authorization
  and isolation, usage ledger row with feature `tag_suggestion`, schema guard
  and RLS for `tag_embeddings`.
- Web tests: suggest button loads chips, accepting adds a tag without
  removing manual tags, rejecting dismisses it, empty/error states render,
  viewers see no suggestion control, ten-locale key parity.
- Full API `ruff`/`pytest`, web `tsc`/`eslint`/`vitest`/`build`; deployed to
  `secondbrain-test` and verified live.
