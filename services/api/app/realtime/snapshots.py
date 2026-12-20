from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncEngine

from app.documents.content import content_hash, normalize_content
from app.documents.plaintext import extract_plaintext
from app.documents.service import enqueue_outbox, snapshot_version, sync_wiki_links
from app.errors import ProblemException
from app.models import documents, realtime_document_states, realtime_snapshots
from app.tenancy import tenant_transaction


async def persist_realtime_snapshot(
    engine: AsyncEngine,
    *,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    content: dict[str, Any],
    snapshot_id: str,
    actor_user_id: uuid.UUID | None = None,
    state_bytes: bytes | None = None,
) -> dict[str, Any]:
    content = normalize_content(content)
    plaintext = extract_plaintext(content)
    service_session = actor_user_id or uuid.UUID(int=0)
    async with tenant_transaction(engine, tenant_id, service_session) as conn:
        existing_version = (
            await conn.execute(
                select(realtime_snapshots.c.version).where(
                    realtime_snapshots.c.tenant_id == tenant_id,
                    realtime_snapshots.c.snapshot_id == snapshot_id,
                )
            )
        ).scalar_one_or_none()
        if existing_version is not None:
            return {"status": "duplicate", "version": int(existing_version)}

        doc = (
            (
                await conn.execute(
                    select(documents)
                    .where(
                        documents.c.id == document_id,
                        documents.c.tenant_id == tenant_id,
                        documents.c.deleted_at.is_(None),
                    )
                    .with_for_update()
                )
            )
            .mappings()
            .first()
        )
        if doc is None:
            raise ProblemException(404, "document-not-found", "Document not found")

        new_hash = content_hash(doc["title"], content)
        if state_bytes is not None:
            await _upsert_state(conn, tenant_id, document_id, state_bytes)
        if new_hash == doc["content_hash"]:
            await conn.execute(
                insert(realtime_snapshots).values(
                    tenant_id=tenant_id,
                    snapshot_id=snapshot_id,
                    document_id=document_id,
                    version=doc["version"],
                    content_hash=new_hash,
                )
            )
            return {"status": "unchanged", "version": int(doc["version"])}

        new_version = int(doc["version"]) + 1
        author = actor_user_id or doc["updated_by"]
        await conn.execute(
            update(documents)
            .where(
                documents.c.id == document_id,
                documents.c.tenant_id == tenant_id,
            )
            .values(
                content=content,
                plaintext=plaintext,
                content_hash=new_hash,
                version=new_version,
                updated_by=author,
                updated_at=func.now(),
            )
        )
        await snapshot_version(
            conn,
            tenant_id=tenant_id,
            document_id=document_id,
            version=new_version,
            title=doc["title"],
            content=content,
            plaintext=plaintext,
            digest=new_hash,
            user_id=author,
            source="realtime",
        )
        await sync_wiki_links(
            conn,
            tenant_id=tenant_id,
            document_id=document_id,
            plaintext=plaintext,
            content=content,
        )
        await enqueue_outbox(
            conn,
            tenant_id=tenant_id,
            event_type="document.changed",
            aggregate_type="document",
            aggregate_id=document_id,
            payload={"document_id": str(document_id)},
        )
        await conn.execute(
            insert(realtime_snapshots).values(
                tenant_id=tenant_id,
                snapshot_id=snapshot_id,
                document_id=document_id,
                version=new_version,
                content_hash=new_hash,
            )
        )
        return {
            "status": "updated",
            "version": new_version,
            "content_hash": new_hash,
        }


async def _upsert_state(conn, tenant_id: uuid.UUID, document_id: uuid.UUID, state: bytes) -> None:
    stmt = (
        pg_insert(realtime_document_states)
        .values(
            tenant_id=tenant_id,
            document_id=document_id,
            state=state,
            updated_at=func.now(),
        )
        .on_conflict_do_update(
            index_elements=["tenant_id", "document_id"],
            set_={"state": state, "updated_at": func.now()},
        )
    )
    await conn.execute(stmt)
