from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.ai.adapters import LatencyTimer
from app.ai.chunking import chunk_text, estimate_tokens
from app.ai.local_models import (
    LocalModelError,
    default_local_runtime,
    embed_local_texts,
    with_e5_prefix,
)
from app.ai.pricing import PriceSnapshot, get_price
from app.ai.registry import (
    LOCAL_EMBEDDING_DIMENSIONS,
    LOCAL_PROVIDER_ID,
)
from app.ai.service import fetch_workspace_settings, record_usage
from app.ids import new_uuid7
from app.models import ai_workspace_settings, document_chunks, documents, search_sync_state
from app.tenancy import tenant_transaction

BATCH_SIZE = 32
CHUNK_TOKEN_TARGET = 400
CHUNK_OVERLAP_PERCENT = 10
SERVICE_USER = uuid.UUID(int=0)


async def _sync_state(
    engine: AsyncEngine,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    version: int,
    status: str,
    last_error: str | None = None,
) -> None:
    async with tenant_transaction(engine, tenant_id, SERVICE_USER) as conn:
        stmt = (
            pg_insert(search_sync_state)
            .values(
                tenant_id=tenant_id,
                document_id=document_id,
                target="embedding",
                indexed_version=version if status == "ok" else 0,
                status=status,
                last_error=(last_error[:500] if last_error else None),
                updated_at=func.now(),
            )
            .on_conflict_do_update(
                index_elements=["tenant_id", "document_id", "target"],
                set_={
                    "indexed_version": (
                        search_sync_state.c.indexed_version
                        if status != "ok"
                        else version
                    ),
                    "status": status,
                    "last_error": (last_error[:500] if last_error else None),
                    "updated_at": func.now(),
                },
            )
        )
        await conn.execute(stmt)


def _resolve_target(
    ws: dict[str, Any],
    generation: str | None,
    provider: str | None,
    model: str | None,
) -> tuple[str, str, str] | None:
    if not ws.get("semantic_enabled"):
        return None
    active_generation = ws.get("embedding_generation")
    target_generation = ws.get("reembed_target_generation")
    if generation is None or generation == active_generation:
        chosen_generation = active_generation
        chosen_provider = ws.get("embedding_provider")
        chosen_model = ws.get("embedding_model")
    elif generation == target_generation:
        chosen_generation = target_generation
        chosen_provider = ws.get("reembed_target_provider") or provider
        chosen_model = ws.get("reembed_target_model") or model
    else:
        return None
    if not chosen_generation or not chosen_provider or not chosen_model:
        return None
    if chosen_provider != LOCAL_PROVIDER_ID:
        return None
    if provider and provider != chosen_provider:
        return None
    if model and model != chosen_model:
        return None
    return str(chosen_generation), str(chosen_provider), str(chosen_model)


async def _upsert_chunk_rows(
    client,
    *,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    generation: str,
    provider: str,
    model: str,
    dimensions: int,
    items: list[dict[str, Any]],
) -> None:
    if not items:
        return
    stmt = pg_insert(document_chunks).values(items)
    stmt = stmt.on_conflict_do_update(
        index_elements=["tenant_id", "document_id", "generation", "chunk_index"],
        set_={
            "text": stmt.excluded.text,
            "token_count": stmt.excluded.token_count,
            "content_hash": stmt.excluded.content_hash,
            "embedding": stmt.excluded.embedding,
            "embedding_provider": stmt.excluded.embedding_provider,
            "embedding_model": stmt.excluded.embedding_model,
            "embedding_dimensions": stmt.excluded.embedding_dimensions,
            "updated_at": func.now(),
        },
    )
    await client.execute(stmt)


async def _record_local_usage(
    conn,
    *,
    tenant_id: uuid.UUID,
    model: str,
    price: PriceSnapshot,
    input_tokens: int,
    latency_ms: int,
    status: str = "ok",
    feature: str = "embedding",
    user_id: uuid.UUID | None = None,
) -> None:
    await record_usage(
        conn,
        tenant_id=tenant_id,
        user_id=user_id,
        provider_config_id=None,
        credential_scope="local",
        feature=feature,
        provider=LOCAL_PROVIDER_ID,
        model=model,
        price=price,
        input_tokens=input_tokens,
        request_units=1,
        usage_is_estimated=True,
        latency_ms=latency_ms,
        status=status,
    )


async def embed_workspace_document(
    engine: AsyncEngine,
    settings,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    *,
    generation: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    runtime=None,
) -> dict[str, Any]:
    """Embed one document's chunks locally for the active/target generation."""
    async with tenant_transaction(engine, tenant_id, SERVICE_USER) as conn:
        ws = await fetch_workspace_settings(conn, tenant_id)
        if not ws.get("semantic_enabled"):
            return {"status": "skipped", "reason": "semantic-disabled"}
        resolved = _resolve_target(ws, generation, provider, model)
        if resolved is None:
            return {"status": "skipped", "reason": "generation-not-active"}
        chosen_generation, chosen_provider, chosen_model = resolved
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
            return {"status": "skipped", "reason": "document-not-found"}
        existing_rows = (
            (
                await conn.execute(
                    select(
                        document_chunks.c.chunk_index,
                        document_chunks.c.content_hash,
                        document_chunks.c.embedding_model,
                        document_chunks.c.embedding.is_not(None).label("has_embedding"),
                    )
                    .where(
                        document_chunks.c.tenant_id == tenant_id,
                        document_chunks.c.document_id == document_id,
                        document_chunks.c.generation == chosen_generation,
                    )
                    .order_by(document_chunks.c.chunk_index)
                )
            )
            .mappings()
            .all()
        )
    try:
        price = get_price(chosen_provider, chosen_model, "embeddings")
    except Exception:  # noqa: BLE001
        return {"status": "skipped", "reason": "model-not-priced"}
    runner = runtime if runtime is not None else default_local_runtime(settings)

    chunks = chunk_text(
        doc["plaintext"],
        max_tokens=CHUNK_TOKEN_TARGET,
        overlap_percent=CHUNK_OVERLAP_PERCENT,
    )
    existing_by_index = {int(row["chunk_index"]): row for row in existing_rows}
    stale_indexes = [idx for idx in existing_by_index if idx >= len(chunks)]
    if stale_indexes:
        async with tenant_transaction(engine, tenant_id, SERVICE_USER) as conn:
            await conn.execute(
                delete(document_chunks).where(
                    document_chunks.c.tenant_id == tenant_id,
                    document_chunks.c.document_id == document_id,
                    document_chunks.c.generation == chosen_generation,
                    document_chunks.c.chunk_index.in_(stale_indexes),
                )
            )
    to_embed = []
    for chunk in chunks:
        row = existing_by_index.get(chunk.chunk_index)
        if (
            row is not None
            and row["content_hash"] == chunk.content_hash
            and row["embedding_model"] == chosen_model
            and row["has_embedding"]
        ):
            continue
        to_embed.append(chunk)
    if not to_embed and not chunks:
        async with tenant_transaction(engine, tenant_id, SERVICE_USER) as conn:
            await conn.execute(
                delete(document_chunks).where(
                    document_chunks.c.tenant_id == tenant_id,
                    document_chunks.c.document_id == document_id,
                    document_chunks.c.generation == chosen_generation,
                )
            )
        await _sync_state(engine, tenant_id, document_id, int(doc["version"]), "ok")
        return {"status": "unchanged", "chunks": 0}
    if not to_embed:
        await _sync_state(engine, tenant_id, document_id, int(doc["version"]), "ok")
        return {"status": "unchanged", "chunks": len(chunks)}

    embedded_count = 0
    for start in range(0, len(to_embed), BATCH_SIZE):
        batch = to_embed[start : start + BATCH_SIZE]
        texts = [with_e5_prefix("passage", item.text) for item in batch]
        tokens = sum(estimate_tokens(text) for text in texts)
        with LatencyTimer() as timer:
            try:
                vectors = await embed_local_texts(
                    texts, model=chosen_model, runtime=runner
                )
            except LocalModelError as exc:
                async with tenant_transaction(engine, tenant_id, SERVICE_USER) as conn:
                    await _record_local_usage(
                        conn,
                        tenant_id=tenant_id,
                        model=chosen_model,
                        price=price,
                        input_tokens=0,
                        latency_ms=timer.latency_ms,
                        status="error",
                    )
                await _sync_state(
                    engine,
                    tenant_id,
                    document_id,
                    int(doc["version"]),
                    "error",
                    last_error=str(exc),
                )
                return {"status": "model-unavailable", "chunks": embedded_count}
        async with tenant_transaction(engine, tenant_id, SERVICE_USER) as conn:
            await _record_local_usage(
                conn,
                tenant_id=tenant_id,
                model=chosen_model,
                price=price,
                input_tokens=tokens,
                latency_ms=timer.latency_ms,
            )
            items = []
            for chunk, vector in zip(batch, vectors, strict=True):
                items.append(
                    {
                        "id": new_uuid7(),
                        "tenant_id": tenant_id,
                        "document_id": document_id,
                        "generation": chosen_generation,
                        "chunk_index": chunk.chunk_index,
                        "text": chunk.text,
                        "token_count": chunk.token_count,
                        "content_hash": chunk.content_hash,
                        "embedding": vector,
                        "embedding_provider": LOCAL_PROVIDER_ID,
                        "embedding_model": chosen_model,
                        "embedding_dimensions": LOCAL_EMBEDDING_DIMENSIONS,
                    }
                )
            await _upsert_chunk_rows(
                conn,
                tenant_id=tenant_id,
                document_id=document_id,
                generation=chosen_generation,
                provider=LOCAL_PROVIDER_ID,
                model=chosen_model,
                dimensions=LOCAL_EMBEDDING_DIMENSIONS,
                items=items,
            )
        embedded_count += len(batch)

    await _sync_state(engine, tenant_id, document_id, int(doc["version"]), "ok")
    return {
        "status": "embedded",
        "chunks": len(chunks),
        "embedded_chunks": embedded_count,
        "generation": chosen_generation,
        "model": chosen_model,
    }


async def backfill_workspace(
    engine: AsyncEngine,
    settings,
    tenant_id: uuid.UUID,
    *,
    generation: str,
    provider: str,
    model: str,
    runtime=None,
) -> dict[str, Any]:
    async with tenant_transaction(engine, tenant_id, SERVICE_USER) as conn:
        ws = await fetch_workspace_settings(conn, tenant_id)
        is_reembed = (
            generation == ws.get("reembed_target_generation")
            and generation != ws.get("embedding_generation")
        )
        active_generation = ws.get("embedding_generation")
        if generation not in (active_generation, ws.get("reembed_target_generation")):
            return {"status": "stale-generation"}
        doc_ids = (
            (
                await conn.execute(
                    select(documents.c.id)
                    .where(
                        documents.c.tenant_id == tenant_id,
                        documents.c.deleted_at.is_(None),
                    )
                    .order_by(documents.c.updated_at)
                )
            )
            .scalars()
            .all()
        )
    embedded_documents = 0
    embedded_chunks = 0
    failed_documents = 0
    for doc_id in doc_ids:
        result = await embed_workspace_document(
            engine,
            settings,
            tenant_id,
            doc_id,
            generation=generation,
            provider=provider,
            model=model,
            runtime=runtime,
        )
        status = result.get("status")
        if status in ("embedded", "unchanged"):
            embedded_documents += 1
            embedded_chunks += int(result.get("embedded_chunks") or 0)
        elif status == "skipped" and result.get("reason") == "semantic-disabled":
            return {"status": "skipped", "reason": "semantic-disabled"}
        else:
            failed_documents += 1
            if status == "model-unavailable":
                break
    if is_reembed:
        async with tenant_transaction(engine, tenant_id, SERVICE_USER) as conn:
            if failed_documents == 0:
                await conn.execute(
                    update_settings_values(
                        tenant_id=tenant_id,
                        provider=provider,
                        model=model,
                        generation=generation,
                    )
                )
                await conn.execute(
                    delete(document_chunks).where(
                        document_chunks.c.tenant_id == tenant_id,
                        document_chunks.c.generation != generation,
                    )
                )
                return {
                    "status": "completed",
                    "documents": embedded_documents,
                    "embedded_chunks": embedded_chunks,
                }
            await conn.execute(
                ai_workspace_settings.update()
                .where(ai_workspace_settings.c.tenant_id == tenant_id)
                .values(reembed_status="failed", updated_at=func.now())
            )
            return {
                "status": "failed",
                "documents": embedded_documents,
                "embedded_chunks": embedded_chunks,
                "failed_documents": failed_documents,
            }
    return {
        "status": "completed" if failed_documents == 0 else "failed",
        "documents": embedded_documents,
        "embedded_chunks": embedded_chunks,
        "failed_documents": failed_documents,
    }


def update_settings_values(
    *, tenant_id: uuid.UUID, provider: str, model: str, generation: str
):
    return (
        ai_workspace_settings.update()
        .where(ai_workspace_settings.c.tenant_id == tenant_id)
        .values(
            embedding_provider=provider,
            embedding_model=model,
            embedding_generation=generation,
            embedding_dimensions=LOCAL_EMBEDDING_DIMENSIONS,
            reembed_status="completed",
            reembed_target_provider=None,
            reembed_target_model=None,
            reembed_target_generation=None,
            reembed_started_at=None,
            updated_at=func.now(),
        )
    )
