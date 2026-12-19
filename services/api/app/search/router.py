from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.ai.adapters import LatencyTimer, ProviderCallError, embed_texts, rerank_documents
from app.ai.crypto import CredentialCipher
from app.ai.pricing import get_price
from app.ai.registry import STORAGE_EMBEDDING_DIMENSIONS
from app.ai.service import (
    check_budget_for_scope,
    fetch_workspace_settings,
    record_usage_standalone,
    resolve_provider_credential,
)
from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.documents.service import enqueue_outbox
from app.errors import ProblemException
from app.models import documents
from app.search.meili import MeiliError
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/search", tags=["search"])

RRF_K = 60
KEYWORD_CANDIDATES = 50
VECTOR_CANDIDATES = 50
RERANK_TOP = 20
SNIPPET_LIMIT = 240


class SearchResult(BaseModel):
    id: uuid.UUID
    title: str
    version: int
    created_at: datetime
    updated_at: datetime
    space_id: uuid.UUID | None = None
    inbox: bool = True
    snippet: str
    rank: float


class SearchResponse(BaseModel):
    items: list[SearchResult]
    total: int
    mode: str = "fts"
    degraded: bool = False
    degraded_reason: str | None = None
    reranked: bool = False
    semantic_enabled: bool = False


class ReindexResponse(BaseModel):
    status: str


def _attribute_filters(
    tenant_id: uuid.UUID,
    *,
    tag: str | None,
    space_id: uuid.UUID | None,
    updated_after: datetime | None,
    updated_before: datetime | None,
    has_attachment: bool | None,
) -> tuple[list[str], dict[str, Any]]:
    clauses = ["d.tenant_id = :tid", "d.deleted_at IS NULL"]
    params: dict[str, Any] = {"tid": tenant_id}
    if tag:
        clauses.append(
            "EXISTS (SELECT 1 FROM document_tags dt JOIN tags t "
            "ON t.tenant_id = dt.tenant_id AND t.id = dt.tag_id "
            "WHERE dt.tenant_id = d.tenant_id AND dt.document_id = d.id "
            "AND lower(t.name) = lower(:tag))"
        )
        params["tag"] = tag.strip()
    if space_id is not None:
        clauses.append("d.space_id = :space_id")
        params["space_id"] = space_id
    if updated_after is not None:
        clauses.append("d.updated_at >= :updated_after")
        params["updated_after"] = updated_after.astimezone(UTC)
    if updated_before is not None:
        clauses.append("d.updated_at < :updated_before")
        params["updated_before"] = updated_before.astimezone(UTC)
    if has_attachment is True:
        clauses.append(
            "EXISTS (SELECT 1 FROM attachments a WHERE a.tenant_id = d.tenant_id "
            "AND a.document_id = d.id AND a.deleted_at IS NULL)"
        )
    elif has_attachment is False:
        clauses.append(
            "NOT EXISTS (SELECT 1 FROM attachments a WHERE a.tenant_id = d.tenant_id "
            "AND a.document_id = d.id AND a.deleted_at IS NULL)"
        )
    return clauses, params


async def _fts_rows(
    conn: AsyncConnection,
    *,
    clauses: list[str],
    params: dict[str, Any],
    q: str,
    limit: int,
    offset: int,
    with_total: bool,
) -> tuple[list[dict[str, Any]], int | None]:
    search_clause = (
        "(d.search_vector @@ websearch_to_tsquery('simple', :q) "
        "OR d.title ILIKE :like OR d.plaintext ILIKE :like)"
    )
    where_sql = " AND ".join([*clauses, search_clause])
    local = {**params, "q": q, "like": f"%{q}%", "limit": limit, "offset": offset}
    base_sql = f"FROM documents d WHERE {where_sql}"
    total = None
    if with_total:
        total = int((await conn.execute(text(f"SELECT count(*) {base_sql}"), local)).scalar_one())
    rows_sql = text(
        f"""
        SELECT d.id, d.title, d.version, d.created_at, d.updated_at,
               d.space_id, d.inbox,
               d.plaintext,
               ts_rank_cd(d.search_vector, websearch_to_tsquery('simple', :q)) AS rank,
               ts_headline(
                 'simple', d.plaintext, websearch_to_tsquery('simple', :q),
                 'MaxFragments=2, MaxWords=30, MinWords=5, StartSel=**, StopSel=**'
               ) AS snippet
        {base_sql}
        ORDER BY rank DESC, d.updated_at DESC, d.id DESC
        LIMIT :limit OFFSET :offset
        """
    )
    rows = (await conn.execute(rows_sql, local)).mappings().all()
    items = []
    for row in rows:
        item = dict(row)
        item["snippet"] = row["snippet"] or ""
        item["rank"] = float(row["rank"] or 0.0)
        items.append(item)
    return items, total


async def _hydrate_documents(
    conn: AsyncConnection, tenant_id: uuid.UUID, ids: list[uuid.UUID]
) -> dict[uuid.UUID, dict[str, Any]]:
    if not ids:
        return {}
    rows = (
        (
            await conn.execute(
                select(
                    documents.c.id,
                    documents.c.title,
                    documents.c.version,
                    documents.c.created_at,
                    documents.c.updated_at,
                    documents.c.space_id,
                    documents.c.inbox,
                    documents.c.plaintext,
                ).where(
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                    documents.c.id.in_(ids),
                )
            )
        )
        .mappings()
        .all()
    )
    return {row["id"]: dict(row) for row in rows}


async def _resolve_ai_credential(
    conn: AsyncConnection,
    *,
    tenant_id: uuid.UUID,
    provider: str,
    user_id: uuid.UUID,
    allow_personal: bool,
    tenant_only: bool = False,
) -> dict[str, Any] | None:
    return await resolve_provider_credential(
        conn,
        tenant_id=tenant_id,
        provider=provider,
        user_id=user_id,
        allow_personal=allow_personal,
        tenant_only=tenant_only,
    )


async def _query_embedding(
    engine,
    settings,
    principal: Principal,
    tenant_id: uuid.UUID,
    ws: dict[str, Any],
    q: str,
    transport,
) -> tuple[list[float] | None, str | None]:
    provider = ws.get("embedding_provider")
    model = ws.get("embedding_model")
    if not provider or not model:
        return None, "provider-not-configured"
    try:
        cipher = CredentialCipher.from_settings(settings)
    except ProblemException:
        return None, "provider-not-configured"
    try:
        async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
            credential = await _resolve_ai_credential(
                conn,
                tenant_id=tenant_id,
                provider=provider,
                user_id=principal.user_id,
                allow_personal=bool(ws.get("allow_personal_credentials", True)),
            )
            if credential is None:
                return None, "provider-not-configured"
            try:
                api_key = cipher.decrypt(bytes(credential["encrypted_credentials"]))
            except Exception:  # noqa: BLE001
                return None, "credential-unavailable"
            scope = str(credential["scope"])
            credential_id = credential["id"]
            await check_budget_for_scope(conn, tenant_id, principal.user_id, scope)
    except ProblemException as exc:
        if exc.status == 429:
            return None, "budget"
        return None, "provider-not-configured"
    price = get_price(provider, model, "embeddings")
    with LatencyTimer() as timer:
        try:
            result = await embed_texts(
                settings,
                api_key=api_key,
                provider=provider,
                model=model,
                inputs=[q],
                dimensions=STORAGE_EMBEDDING_DIMENSIONS,
                transport=transport,
            )
        except ProviderCallError:
            await record_usage_standalone(
                engine,
                tenant_id=tenant_id,
                user_id=principal.user_id,
                actor_user_id=principal.user_id,
                provider_config_id=credential_id,
                credential_scope=scope,
                feature="query_embedding",
                provider=provider,
                model=model,
                price=price,
                input_tokens=0,
                status="error",
                latency_ms=timer.latency_ms,
            )
            return None, "provider-error"
    await record_usage_standalone(
        engine,
        tenant_id=tenant_id,
        user_id=principal.user_id,
        actor_user_id=principal.user_id,
        provider_config_id=credential_id,
        credential_scope=scope,
        feature="query_embedding",
        provider=provider,
        model=model,
        price=price,
        input_tokens=result.input_tokens,
        request_units=1,
        usage_is_estimated=result.estimated_tokens,
        latency_ms=timer.latency_ms,
    )
    return result.vectors[0], None


async def _vector_candidates(
    conn: AsyncConnection,
    *,
    tenant_id: uuid.UUID,
    ws: dict[str, Any],
    vector: list[float],
    clauses: list[str],
    params: dict[str, Any],
) -> list[uuid.UUID]:
    vector_literal = "[" + ",".join(f"{float(value):.8g}" for value in vector) + "]"
    local = {
        **params,
        "generation": ws["embedding_generation"],
        "model": ws["embedding_model"],
        "qvec": vector_literal,
        "vec_limit": VECTOR_CANDIDATES,
    }
    sql = text(
        f"""
        SELECT dc.document_id AS id,
               min(dc.embedding <=> CAST(:qvec AS vector)) AS distance
        FROM document_chunks dc
        JOIN documents d ON d.tenant_id = dc.tenant_id AND d.id = dc.document_id
        WHERE dc.tenant_id = :tid
          AND dc.generation = :generation
          AND dc.embedding_model = :model
          AND dc.embedding IS NOT NULL
          AND {" AND ".join(clauses)}
        GROUP BY dc.document_id
        HAVING min(dc.embedding <=> CAST(:qvec AS vector)) < 1.0
        ORDER BY distance ASC
        LIMIT :vec_limit
        """
    )
    rows = (await conn.execute(sql, local)).mappings().all()
    return [row["id"] for row in rows]


async def _rerank_candidates(
    engine,
    settings,
    principal: Principal,
    tenant_id: uuid.UUID,
    ws: dict[str, Any],
    q: str,
    candidates: list[tuple[uuid.UUID, str]],
    transport,
) -> tuple[list[int] | None, str | None]:
    provider = ws.get("rerank_provider")
    model = ws.get("rerank_model")
    if not provider or not model:
        return None, "rerank-not-configured"
    try:
        cipher = CredentialCipher.from_settings(settings)
    except ProblemException:
        return None, "rerank-not-configured"
    try:
        async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
            credential = await _resolve_ai_credential(
                conn,
                tenant_id=tenant_id,
                provider=provider,
                user_id=principal.user_id,
                allow_personal=bool(ws.get("allow_personal_credentials", True)),
            )
            if credential is None:
                return None, "rerank-not-configured"
            try:
                api_key = cipher.decrypt(bytes(credential["encrypted_credentials"]))
            except Exception:  # noqa: BLE001
                return None, "rerank-not-configured"
            scope = str(credential["scope"])
            credential_id = credential["id"]
            await check_budget_for_scope(conn, tenant_id, principal.user_id, scope)
    except ProblemException as exc:
        if exc.status == 429:
            return None, "rerank-budget"
        return None, "rerank-not-configured"
    price = get_price(provider, model, "rerank")
    documents_text = [text_value[:1200] for _, text_value in candidates]
    with LatencyTimer() as timer:
        try:
            result = await rerank_documents(
                settings,
                api_key=api_key,
                provider=provider,
                model=model,
                query=q,
                documents=documents_text,
                top_n=len(documents_text),
                transport=transport,
            )
        except ProviderCallError:
            await record_usage_standalone(
                engine,
                tenant_id=tenant_id,
                user_id=principal.user_id,
                actor_user_id=principal.user_id,
                provider_config_id=credential_id,
                credential_scope=scope,
                feature="rerank",
                provider=provider,
                model=model,
                price=price,
                input_tokens=0,
                request_units=1,
                status="error",
                latency_ms=timer.latency_ms,
            )
            return None, "rerank-failed"
    await record_usage_standalone(
        engine,
        tenant_id=tenant_id,
        user_id=principal.user_id,
        actor_user_id=principal.user_id,
        provider_config_id=credential_id,
        credential_scope=scope,
        feature="rerank",
        provider=provider,
        model=model,
        price=price,
        input_tokens=result.input_tokens,
        request_units=result.request_units,
        usage_is_estimated=result.estimated_tokens,
        latency_ms=timer.latency_ms,
    )
    return [item.index for item in result.items], None


async def _keyword_search(
    request: Request,
    engine,
    *,
    tenant_id: uuid.UUID,
    q: str,
    tag: str | None,
    space_id: uuid.UUID | None,
    updated_after: datetime | None,
    updated_before: datetime | None,
    has_attachment: bool | None,
    limit: int,
    offset: int,
    with_total: bool,
) -> tuple[list[dict[str, Any]], int | None, str | None]:
    """Return keyword candidates and an optional degraded reason."""
    meili = getattr(request.app.state, "meili_client", None)
    if meili is not None and meili.enabled:
        try:
            result = await meili.search(
                str(tenant_id),
                q,
                tag=tag.strip() if tag else None,
                space_id=str(space_id) if space_id else None,
                updated_after=updated_after.astimezone(UTC).timestamp()
                if updated_after
                else None,
                updated_before=updated_before.astimezone(UTC).timestamp()
                if updated_before
                else None,
                has_attachment=has_attachment,
                limit=limit,
                offset=offset,
            )
            ids = []
            snippet_map: dict[uuid.UUID, str] = {}
            rank_map: dict[uuid.UUID, float] = {}
            for position, item in enumerate(result["items"]):
                try:
                    doc_id = uuid.UUID(item["id"])
                except ValueError:
                    continue
                ids.append(doc_id)
                snippet_map[doc_id] = item["snippet"]
                rank_map[doc_id] = float(item["rank"]) if item["rank"] else 1.0 / (position + 1)
            async with tenant_transaction(engine, tenant_id, uuid.UUID(int=0)) as conn:
                hydrated = await _hydrate_documents(conn, tenant_id, ids)
            items = []
            for doc_id in ids:
                row = hydrated.get(doc_id)
                if row is None:
                    continue
                row["snippet"] = snippet_map.get(doc_id) or (row["plaintext"] or "")[:SNIPPET_LIMIT]
                row["rank"] = rank_map.get(doc_id, 0.0)
                items.append(row)
            total = int(result["total"]) if with_total else None
            return items, total, None
        except MeiliError:
            pass
    clauses, params = _attribute_filters(
        tenant_id,
        tag=tag,
        space_id=space_id,
        updated_after=updated_after,
        updated_before=updated_before,
        has_attachment=has_attachment,
    )
    async with tenant_transaction(engine, tenant_id, uuid.UUID(int=0)) as conn:
        items, total = await _fts_rows(
            conn,
            clauses=clauses,
            params=params,
            q=q,
            limit=limit,
            offset=offset,
            with_total=with_total,
        )
    degraded_reason = "meilisearch-unavailable" if (meili is not None and meili.enabled) else None
    return items, total, degraded_reason


def _to_result(
    row: dict[str, Any], *, snippet: str | None = None, rank: float | None = None
) -> SearchResult:
    return SearchResult(
        id=row["id"],
        title=row["title"],
        version=row["version"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        space_id=row["space_id"],
        inbox=bool(row["inbox"]),
        snippet=snippet if snippet is not None else (row.get("snippet") or ""),
        rank=rank if rank is not None else float(row.get("rank") or 0.0),
    )


@router.get("", response_model=SearchResponse)
async def search_documents(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    q: Annotated[str, Query(min_length=1, max_length=500)],
    tag: Annotated[str | None, Query(max_length=60)] = None,
    space_id: Annotated[uuid.UUID | None, Query()] = None,
    updated_after: Annotated[datetime | None, Query()] = None,
    updated_before: Annotated[datetime | None, Query()] = None,
    has_attachment: Annotated[bool | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
) -> SearchResponse:
    engine = get_engine(request)
    settings = request.app.state.settings
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    transport = getattr(request.app.state, "ai_transport", None)

    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        ws = await fetch_workspace_settings(conn, tenant_id)
    semantic_enabled = bool(ws.get("semantic_enabled") and ws.get("embedding_provider"))

    if not semantic_enabled:
        rerank_enabled = bool(ws.get("rerank_enabled"))
        fetch_limit = KEYWORD_CANDIDATES if rerank_enabled else limit
        fetch_offset = 0 if rerank_enabled else offset
        items, total, degraded_reason = await _keyword_search(
            request,
            engine,
            tenant_id=tenant_id,
            q=q,
            tag=tag,
            space_id=space_id,
            updated_after=updated_after,
            updated_before=updated_before,
            has_attachment=has_attachment,
            limit=fetch_limit,
            offset=fetch_offset,
            with_total=True,
        )
        reranked = False
        if rerank_enabled and items:
            candidates = items[:RERANK_TOP]
            rerank_inputs = [
                (
                    item["id"],
                    f"{item['title']}\n\n"
                    f"{(item.get('plaintext') or item.get('snippet') or '')[:1000]}",
                )
                for item in candidates
            ]
            order, rerank_reason = await _rerank_candidates(
                engine, settings, principal, tenant_id, ws, q, rerank_inputs, transport
            )
            if order is not None:
                by_id = {item["id"]: item for item in candidates}
                new_top = []
                seen: set[uuid.UUID] = set()
                for index in order:
                    if 0 <= index < len(candidates):
                        doc_id = candidates[index]["id"]
                        if doc_id not in seen:
                            new_top.append(by_id[doc_id])
                            seen.add(doc_id)
                for item in candidates:
                    if item["id"] not in seen:
                        new_top.append(item)
                        seen.add(item["id"])
                rest = items[len(candidates) :]
                items = new_top + rest
                reranked = True
            elif rerank_reason and degraded_reason is None:
                degraded_reason = rerank_reason
        if rerank_enabled:
            items = items[offset : offset + limit]
            total = int(total or 0)
        return SearchResponse(
            items=[_to_result(item) for item in items],
            total=int(total or 0),
            mode="fts",
            degraded=degraded_reason is not None,
            degraded_reason=degraded_reason,
            reranked=reranked,
            semantic_enabled=False,
        )

    degraded_reason: str | None = None
    vector, vector_reason = await _query_embedding(
        engine, settings, principal, tenant_id, ws, q, transport
    )
    if vector is None:
        degraded_reason = vector_reason

    keyword_items, _, keyword_degraded = await _keyword_search(
        request,
        engine,
        tenant_id=tenant_id,
        q=q,
        tag=tag,
        space_id=space_id,
        updated_after=updated_after,
        updated_before=updated_before,
        has_attachment=has_attachment,
        limit=KEYWORD_CANDIDATES,
        offset=0,
        with_total=False,
    )
    if keyword_degraded and degraded_reason is None:
        degraded_reason = keyword_degraded

    keyword_ids = [item["id"] for item in keyword_items]
    keyword_snippets = {item["id"]: item["snippet"] for item in keyword_items}
    vector_ids: list[uuid.UUID] = []
    if vector is not None:
        clauses, params = _attribute_filters(
            tenant_id,
            tag=tag,
            space_id=space_id,
            updated_after=updated_after,
            updated_before=updated_before,
            has_attachment=has_attachment,
        )
        async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
            vector_ids = await _vector_candidates(
                conn,
                tenant_id=tenant_id,
                ws=ws,
                vector=vector,
                clauses=clauses,
                params=params,
            )

    fused: dict[uuid.UUID, float] = {}
    first_seen: dict[uuid.UUID, int] = {}
    for position, doc_id in enumerate(keyword_ids):
        fused[doc_id] = fused.get(doc_id, 0.0) + 1.0 / (RRF_K + position + 1)
        first_seen.setdefault(doc_id, len(first_seen))
    for position, doc_id in enumerate(vector_ids):
        fused[doc_id] = fused.get(doc_id, 0.0) + 1.0 / (RRF_K + position + 1)
        first_seen.setdefault(doc_id, len(first_seen))
    ordered_ids = sorted(fused, key=lambda doc_id: (-fused[doc_id], first_seen[doc_id]))

    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        hydrated = await _hydrate_documents(conn, tenant_id, ordered_ids)
    ordered_ids = [doc_id for doc_id in ordered_ids if doc_id in hydrated]
    reranked = False
    if ws.get("rerank_enabled") and len(ordered_ids) > 0:
        candidates = ordered_ids[:RERANK_TOP]
        rerank_inputs = [
            (
                doc_id,
                f"{hydrated[doc_id]['title']}\n\n"
                f"{(hydrated[doc_id].get('plaintext') or keyword_snippets.get(doc_id, ''))[:1000]}",
            )
            for doc_id in candidates
        ]
        order, rerank_reason = await _rerank_candidates(
            engine, settings, principal, tenant_id, ws, q, rerank_inputs, transport
        )
        if order is not None:
            new_top: list[uuid.UUID] = []
            seen: set[uuid.UUID] = set()
            for index in order:
                if 0 <= index < len(candidates) and candidates[index] not in seen:
                    new_top.append(candidates[index])
                    seen.add(candidates[index])
            for doc_id in candidates:
                if doc_id not in seen:
                    new_top.append(doc_id)
                    seen.add(doc_id)
            ordered_ids = new_top + ordered_ids[RERANK_TOP:]
            reranked = True
        elif rerank_reason and degraded_reason is None:
            degraded_reason = rerank_reason

    total = len(ordered_ids)
    window = ordered_ids[offset : offset + limit]
    items = [
        _to_result(
            hydrated[doc_id],
            snippet=keyword_snippets.get(doc_id)
            or (hydrated[doc_id].get("plaintext") or "")[:SNIPPET_LIMIT],
            rank=fused[doc_id],
        )
        for doc_id in window
    ]
    return SearchResponse(
        items=items,
        total=total,
        mode="hybrid" if vector is not None else "fts",
        degraded=degraded_reason is not None,
        degraded_reason=degraded_reason,
        reranked=reranked,
        semantic_enabled=True,
    )


@router.post("/reindex", response_model=ReindexResponse, status_code=202)
async def reindex_search(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> ReindexResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "admin")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        await enqueue_outbox(
            conn,
            tenant_id=tenant_id,
            event_type="search.reindex",
            aggregate_type="workspace",
            aggregate_id=tenant_id,
            payload={},
        )
    return ReindexResponse(status="queued")
