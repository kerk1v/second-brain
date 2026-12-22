"""Local existing-tag suggestions for notes (ADR 0046).

Uses the local CPU embedding model only: no external provider credentials,
budget or network calls. Existing tags are ranked by cosine similarity to the
note; tag vectors prefer centroids of notes already carrying the tag and fall
back to cached `topic: <tag>` name embeddings. Suggestions are advisory; the
API never changes a note's tags.
"""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import Text, cast, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.ai.adapters import LatencyTimer
from app.ai.chunking import estimate_tokens
from app.ai.local_models import LocalModelError, embed_local_texts, with_e5_prefix
from app.ai.pricing import get_price
from app.ai.registry import LOCAL_EMBEDDING_MODEL, LOCAL_PROVIDER_ID
from app.ai.service import fetch_workspace_settings, record_usage
from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.errors import ProblemException
from app.models import (
    document_tags,
    documents,
    search_sync_state,
    tag_embeddings,
    tags,
)
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}", tags=["tags"])

# Thresholds calibrated against intfloat/multilingual-e5-small (see ADR 0046):
# note centroids separate related/unrelated tags more strongly than tag names.
CENTROID_MIN_SIMILARITY = 0.86
NAME_MIN_SIMILARITY = 0.815
RELATIVE_MARGIN = 0.025
NOTE_TEXT_LIMIT = 1600


class TagSuggestionOut(BaseModel):
    id: uuid.UUID
    name: str
    score: float
    source: Literal["centroid", "name"]


class TagSuggestionsResponse(BaseModel):
    items: list[TagSuggestionOut]
    degraded: bool = False
    degraded_reason: str | None = None
    model: str | None = None


def _parse_vector(value: Any) -> list[float]:
    if value is None:
        return []
    if isinstance(value, list):
        return [float(item) for item in value]
    raw = str(value).strip()
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except ValueError:
        return []
    if not isinstance(parsed, list):
        return []
    return [float(item) for item in parsed]


def _cosine(first: list[float], second: list[float]) -> float:
    if not first or not second or len(first) != len(second):
        return 0.0
    dot = sum(a * b for a, b in zip(first, second, strict=True))
    first_norm = math.sqrt(sum(a * a for a in first))
    second_norm = math.sqrt(sum(b * b for b in second))
    if first_norm == 0.0 or second_norm == 0.0:
        return 0.0
    return dot / (first_norm * second_norm)


def _tag_embedding_text(name: str) -> str:
    return f"topic: {' '.join(name.split())}"


def _note_embedding_text(title: str, plaintext: str) -> str:
    parts: list[str] = []
    clean_title = " ".join((title or "").split()).strip()
    if clean_title:
        parts.append(clean_title[:500])
    body = (plaintext or "").strip()
    if body:
        parts.append(body[:NOTE_TEXT_LIMIT])
    return "\n\n".join(parts).strip()


def _hash_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


async def _record_local_usage(
    conn: AsyncConnection,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    model: str,
    input_tokens: int,
    latency_ms: int,
    status: str,
) -> None:
    await record_usage(
        conn,
        tenant_id=tenant_id,
        user_id=user_id,
        provider_config_id=None,
        credential_scope="local",
        feature="tag_suggestion",
        provider=LOCAL_PROVIDER_ID,
        model=model,
        price=get_price(LOCAL_PROVIDER_ID, model, "embeddings"),
        input_tokens=input_tokens,
        request_units=1,
        usage_is_estimated=True,
        latency_ms=latency_ms,
        status=status,
    )


async def _load_context(
    conn: AsyncConnection,
    *,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
) -> dict[str, Any] | None:
    doc = (
        (
            await conn.execute(
                select(
                    documents.c.id,
                    documents.c.title,
                    documents.c.plaintext,
                    documents.c.version,
                ).where(
                    documents.c.id == document_id,
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                )
            )
        )
        .mappings()
        .first()
    )
    if doc is None:
        return None
    existing_tag_ids = set(
        (
            await conn.execute(
                select(document_tags.c.tag_id).where(
                    document_tags.c.tenant_id == tenant_id,
                    document_tags.c.document_id == document_id,
                )
            )
        )
        .scalars()
        .all()
    )
    tag_rows = (
        (
            await conn.execute(
                select(tags.c.id, tags.c.name)
                .where(tags.c.tenant_id == tenant_id)
                .order_by(func.lower(tags.c.name))
            )
        )
        .mappings()
        .all()
    )
    candidate_tags = [dict(row) for row in tag_rows if row["id"] not in existing_tag_ids]
    ws = await fetch_workspace_settings(conn, tenant_id)
    generation = str(ws.get("embedding_generation") or "gen-default")
    model = LOCAL_EMBEDDING_MODEL

    note_vector: list[float] | None = None
    sync_row = (
        (
            await conn.execute(
                select(
                    search_sync_state.c.status,
                    search_sync_state.c.indexed_version,
                ).where(
                    search_sync_state.c.tenant_id == tenant_id,
                    search_sync_state.c.document_id == document_id,
                    search_sync_state.c.target == "embedding",
                )
            )
        )
        .mappings()
        .first()
    )
    if (
        sync_row is not None
        and sync_row["status"] == "ok"
        and int(sync_row["indexed_version"]) == int(doc["version"])
    ):
        vector_text = await conn.scalar(
            text(
                """
                SELECT avg(embedding)::text
                FROM document_chunks
                WHERE tenant_id = :tid
                  AND document_id = :did
                  AND generation = :gen
                  AND embedding_model = :model
                  AND embedding IS NOT NULL
                """
            ),
            {
                "tid": tenant_id,
                "did": document_id,
                "gen": generation,
                "model": model,
            },
        )
        note_vector = _parse_vector(vector_text) or None

    centroid_rows = (
        (
            await conn.execute(
                text(
                    """
                    WITH doc_vecs AS (
                      SELECT dt.tag_id, dc.document_id, avg(dc.embedding) AS vec
                      FROM document_tags dt
                      JOIN documents d
                        ON d.tenant_id = dt.tenant_id
                       AND d.id = dt.document_id
                       AND d.deleted_at IS NULL
                      JOIN search_sync_state s
                        ON s.tenant_id = dt.tenant_id
                       AND s.document_id = dt.document_id
                       AND s.target = 'embedding'
                       AND s.status = 'ok'
                       AND s.indexed_version = d.version
                      JOIN document_chunks dc
                        ON dc.tenant_id = dt.tenant_id
                       AND dc.document_id = dt.document_id
                       AND dc.generation = :gen
                       AND dc.embedding_model = :model
                       AND dc.embedding IS NOT NULL
                      WHERE dt.tenant_id = :tid
                      GROUP BY dt.tag_id, dc.document_id
                    )
                    SELECT tag_id, avg(vec)::text AS embedding
                    FROM doc_vecs
                    GROUP BY tag_id
                    """
                ),
                {"tid": tenant_id, "gen": generation, "model": model},
            )
        )
        .mappings()
        .all()
    )
    centroids = {
        row["tag_id"]: _parse_vector(row["embedding"])
        for row in centroid_rows
        if row["embedding"] is not None
    }
    return {
        "document": dict(doc),
        "tags": candidate_tags,
        "model": model,
        "note_vector": note_vector,
        "centroids": centroids,
    }


async def suggest_tags_for_document(
    *,
    engine: AsyncEngine,
    settings: Any,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    limit: int = 3,
    runtime: Any | None = None,
) -> TagSuggestionsResponse:
    async with tenant_transaction(engine, tenant_id, user_id) as conn:
        context = await _load_context(conn, tenant_id=tenant_id, document_id=document_id)
        if context is None:
            raise ProblemException(404, "document-not-found", "Document not found")
        candidate_tags: list[dict[str, Any]] = context["tags"]
        model: str = context["model"]
        if not candidate_tags:
            return TagSuggestionsResponse(items=[], model=model)
        note_vector: list[float] | None = context["note_vector"]
        centroids: dict[uuid.UUID, list[float]] = context["centroids"]
        doc = context["document"]

        name_vectors: dict[uuid.UUID, list[float]] = {}
        missing_name_tags: list[dict[str, Any]] = []
        need_name_tags = [tag for tag in candidate_tags if tag["id"] not in centroids]
        if need_name_tags:
            cached_rows = (
                (
                    await conn.execute(
                        select(
                            tag_embeddings.c.tag_id,
                            tag_embeddings.c.source_hash,
                            cast(tag_embeddings.c.embedding, Text).label("embedding"),
                        ).where(
                            tag_embeddings.c.tenant_id == tenant_id,
                            tag_embeddings.c.model == model,
                            tag_embeddings.c.tag_id.in_(
                                [tag["id"] for tag in need_name_tags]
                            ),
                        )
                    )
                )
                .mappings()
                .all()
            )
            cached = {row["tag_id"]: row for row in cached_rows}
            for tag in need_name_tags:
                input_text = with_e5_prefix("query", _tag_embedding_text(tag["name"]))
                source_hash = _hash_text(input_text)
                row = cached.get(tag["id"])
                if row is not None and row["source_hash"] == source_hash:
                    vector = _parse_vector(row["embedding"])
                    if vector:
                        name_vectors[tag["id"]] = vector
                        continue
                missing_name_tags.append(
                    {"tag": tag, "input": input_text, "source_hash": source_hash}
                )

        note_input: str | None = None
        if note_vector is None:
            note_text = _note_embedding_text(
                str(doc.get("title") or ""), str(doc.get("plaintext") or "")
            )
            if not note_text:
                return TagSuggestionsResponse(items=[], model=model)
            note_input = with_e5_prefix("passage", note_text)

    texts_to_embed: list[str] = []
    if note_input is not None:
        texts_to_embed.append(note_input)
    texts_to_embed.extend(item["input"] for item in missing_name_tags)

    if texts_to_embed:
        tokens = sum(estimate_tokens(value) for value in texts_to_embed)
        with LatencyTimer() as timer:
            try:
                vectors = await embed_local_texts(
                    texts_to_embed, model=model, runtime=runtime, settings=settings
                )
            except LocalModelError:
                async with tenant_transaction(engine, tenant_id, user_id) as conn:
                    await _record_local_usage(
                        conn,
                        tenant_id=tenant_id,
                        user_id=user_id,
                        model=model,
                        input_tokens=0,
                        latency_ms=timer.latency_ms,
                        status="error",
                    )
                return TagSuggestionsResponse(
                    items=[],
                    degraded=True,
                    degraded_reason="embedding-unavailable",
                    model=model,
                )
        offset = 0
        if note_input is not None:
            note_vector = vectors[0]
            offset = 1
        for item, vector in zip(
            missing_name_tags, vectors[offset:], strict=True
        ):
            tag_id = item["tag"]["id"]
            name_vectors[tag_id] = vector
        async with tenant_transaction(engine, tenant_id, user_id) as conn:
            await _record_local_usage(
                conn,
                tenant_id=tenant_id,
                user_id=user_id,
                model=model,
                input_tokens=tokens,
                latency_ms=timer.latency_ms,
                status="ok",
            )
            for item, vector in zip(
                missing_name_tags, vectors[offset:], strict=True
            ):
                stmt = pg_insert(tag_embeddings).values(
                    tenant_id=tenant_id,
                    tag_id=item["tag"]["id"],
                    model=model,
                    dimensions=len(vector),
                    embedding=vector,
                    source_hash=item["source_hash"],
                )
                await conn.execute(
                    stmt.on_conflict_do_update(
                        index_elements=["tenant_id", "tag_id", "model"],
                        set_={
                            "dimensions": len(vector),
                            "embedding": vector,
                            "source_hash": item["source_hash"],
                            "updated_at": func.now(),
                        },
                    )
                )

    if note_vector is None:
        return TagSuggestionsResponse(items=[], model=model)

    scored: list[tuple[float, str, dict[str, Any]]] = []
    for tag in candidate_tags:
        tag_id = tag["id"]
        if tag_id in centroids:
            vector = centroids[tag_id]
            source = "centroid"
            threshold = CENTROID_MIN_SIMILARITY
        elif tag_id in name_vectors:
            vector = name_vectors[tag_id]
            source = "name"
            threshold = NAME_MIN_SIMILARITY
        else:
            continue
        score = _cosine(note_vector, vector)
        if score >= threshold:
            scored.append((score, source, tag))
    if not scored:
        return TagSuggestionsResponse(items=[], model=model)
    best = max(score for score, _, _ in scored)
    scored = [item for item in scored if item[0] >= best - RELATIVE_MARGIN]
    scored.sort(key=lambda item: (-item[0], str(item[2]["name"]).lower()))
    items = [
        TagSuggestionOut(
            id=tag["id"],
            name=tag["name"],
            score=round(score, 4),
            source=source,  # type: ignore[arg-type]
        )
        for score, source, tag in scored[:limit]
    ]
    return TagSuggestionsResponse(items=items, model=model)


@router.get(
    "/documents/{document_id}/tag-suggestions",
    response_model=TagSuggestionsResponse,
)
async def get_tag_suggestions(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    limit: Annotated[int, Query(ge=1, le=10)] = 3,
) -> TagSuggestionsResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    runtime = getattr(request.app.state, "local_runtime", None)
    return await suggest_tags_for_document(
        engine=engine,
        settings=request.app.state.settings,
        tenant_id=tenant_id,
        user_id=principal.user_id,
        document_id=document_id,
        limit=limit,
        runtime=runtime,
    )
