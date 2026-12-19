from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings
from app.documents.service import get_tags_for_documents
from app.models import attachments, document_chunks, documents, search_sync_state
from app.search.meili import INDEX_UID, MeiliClient, MeiliError
from app.tenancy import tenant_transaction

SERVICE_USER = uuid.UUID(int=0)


def get_meili_client(settings: Settings, *, transport=None) -> MeiliClient | None:
    if not settings.meilisearch_enabled:
        return None
    if not settings.meilisearch_url or not settings.meilisearch_api_key:
        return None
    return MeiliClient(settings, transport=transport)


def _timestamp(value: datetime | None) -> float | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.timestamp()


async def _set_sync_state(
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
                target=INDEX_UID,
                indexed_version=version if status == "ok" else 0,
                status=status,
                last_error=last_error[:500] if last_error else None,
                updated_at=func.now(),
            )
            .on_conflict_do_update(
                index_elements=["tenant_id", "document_id", "target"],
                set_={
                    "indexed_version": version if status == "ok" else 0,
                    "status": status,
                    "last_error": last_error[:500] if last_error else None,
                    "updated_at": func.now(),
                },
            )
        )
        await conn.execute(stmt)


async def project_document(
    engine: AsyncEngine,
    settings: Settings,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    *,
    meili: MeiliClient | None = None,
    transport=None,
) -> dict[str, Any]:
    client = meili or get_meili_client(settings, transport=transport)
    if client is None or not client.enabled:
        return {"status": "disabled"}
    async with tenant_transaction(engine, tenant_id, SERVICE_USER) as conn:
        row = (
            (
                await conn.execute(
                    select(
                        documents.c.id,
                        documents.c.title,
                        documents.c.plaintext,
                        documents.c.version,
                        documents.c.language,
                        documents.c.space_id,
                        documents.c.inbox,
                        documents.c.created_at,
                        documents.c.updated_at,
                        documents.c.deleted_at,
                    ).where(
                        documents.c.id == document_id,
                        documents.c.tenant_id == tenant_id,
                    )
                )
            )
            .mappings()
            .first()
        )
        if row is None or row["deleted_at"] is not None:
            has_doc = False
            tag_names: list[str] = []
            has_attachment = False
            version = 0
            payload: dict[str, Any] = {}
        else:
            has_doc = True
            tag_map = await get_tags_for_documents(conn, tenant_id, [document_id])
            tag_names = [tag["name"] for tag in tag_map.get(document_id, [])]
            has_attachment = bool(
                await conn.scalar(
                    select(func.count())
                    .select_from(attachments)
                    .where(
                        attachments.c.tenant_id == tenant_id,
                        attachments.c.document_id == document_id,
                        attachments.c.deleted_at.is_(None),
                    )
                )
            )
            version = int(row["version"])
            payload = {
                "id": str(row["id"]),
                "tenant_id": str(tenant_id),
                "title": row["title"],
                "plaintext": row["plaintext"],
                "tags": tag_names,
                "space_id": str(row["space_id"]) if row["space_id"] else None,
                "inbox": bool(row["inbox"]),
                "has_attachment": has_attachment,
                "language": row["language"],
                "version": version,
                "created_at": row["created_at"].isoformat(),
                "updated_at": row["updated_at"].isoformat(),
                "created_at_ts": _timestamp(row["created_at"]),
                "updated_at_ts": _timestamp(row["updated_at"]),
            }
    if not has_doc:
        try:
            await client.delete_document(str(document_id))
        except MeiliError as exc:
            await _set_sync_state(
                engine, tenant_id, document_id, 0, "error", last_error=exc.message
            )
            return {"status": "error", "error": exc.message}
        async with tenant_transaction(engine, tenant_id, SERVICE_USER) as conn:
            await conn.execute(
                delete(search_sync_state).where(
                    search_sync_state.c.tenant_id == tenant_id,
                    search_sync_state.c.document_id == document_id,
                    search_sync_state.c.target == INDEX_UID,
                )
            )
        return {"status": "deleted"}
    try:
        await client.project_document(payload)
    except MeiliError as exc:
        await _set_sync_state(
            engine, tenant_id, document_id, version, "error", last_error=exc.message
        )
        return {"status": "error", "error": exc.message}
    await _set_sync_state(engine, tenant_id, document_id, version, "ok")
    return {"status": "projected", "version": version}


async def delete_document_derived(
    engine: AsyncEngine,
    settings: Settings,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    *,
    meili: MeiliClient | None = None,
    transport=None,
) -> dict[str, Any]:
    async with tenant_transaction(engine, tenant_id, SERVICE_USER) as conn:
        await conn.execute(
            delete(document_chunks).where(
                document_chunks.c.tenant_id == tenant_id,
                document_chunks.c.document_id == document_id,
            )
        )
        await conn.execute(
            delete(search_sync_state).where(
                search_sync_state.c.tenant_id == tenant_id,
                search_sync_state.c.document_id == document_id,
            )
        )
    client = meili or get_meili_client(settings, transport=transport)
    if client is not None and client.enabled:
        try:
            await client.delete_document(str(document_id))
        except MeiliError as exc:
            return {"status": "error", "error": exc.message}
    return {"status": "deleted"}


async def reindex_workspace(
    engine: AsyncEngine,
    settings: Settings,
    tenant_id: uuid.UUID,
    *,
    meili: MeiliClient | None = None,
    transport=None,
) -> dict[str, Any]:
    client = meili or get_meili_client(settings, transport=transport)
    if client is None or not client.enabled:
        return {"status": "disabled"}
    async with tenant_transaction(engine, tenant_id, SERVICE_USER) as conn:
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
        existing_state_ids = (
            (
                await conn.execute(
                    text(
                        "select document_id from search_sync_state "
                        "where tenant_id = :tid and target = :target"
                    ),
                    {"tid": tenant_id, "target": INDEX_UID},
                )
            )
            .scalars()
            .all()
        )
    projected = 0
    failed = 0
    for doc_id in doc_ids:
        result = await project_document(
            engine, settings, tenant_id, doc_id, meili=client, transport=transport
        )
        if result["status"] == "projected":
            projected += 1
        else:
            failed += 1
    for stale_id in set(existing_state_ids) - set(doc_ids):
        try:
            await client.delete_document(str(stale_id))
        except MeiliError:
            pass
        async with tenant_transaction(engine, tenant_id, SERVICE_USER) as conn:
            await conn.execute(
                delete(search_sync_state).where(
                    search_sync_state.c.tenant_id == tenant_id,
                    search_sync_state.c.document_id == stale_id,
                    search_sync_state.c.target == INDEX_UID,
                )
            )
    return {
        "status": "completed" if failed == 0 else "partial",
        "documents": projected,
        "failed": failed,
    }
