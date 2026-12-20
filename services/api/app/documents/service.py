from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from app.documents.content import extract_wiki_links, normalize_content
from app.ids import new_uuid7
from app.models import (
    document_links,
    document_tags,
    document_versions,
    documents,
    outbox_events,
    spaces,
    tags,
)


async def snapshot_version(
    conn: AsyncConnection,
    *,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    version: int,
    title: str,
    content: dict[str, Any],
    plaintext: str,
    digest: str,
    user_id: uuid.UUID,
    source: str,
) -> None:
    await conn.execute(
        insert(document_versions).values(
            id=new_uuid7(),
            tenant_id=tenant_id,
            document_id=document_id,
            version=version,
            title=title,
            content=content,
            plaintext=plaintext,
            content_hash=digest,
            created_by=user_id,
            source=source,
        )
    )


async def sync_wiki_links(
    conn: AsyncConnection,
    *,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    plaintext: str,
) -> None:
    await conn.execute(
        delete(document_links).where(
            document_links.c.tenant_id == tenant_id,
            document_links.c.source_document_id == document_id,
            document_links.c.link_type == "wiki",
        )
    )
    titles = extract_wiki_links(plaintext)
    if not titles:
        return
    rows = (
        (
            await conn.execute(
                select(documents.c.id, documents.c.title).where(
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                    func.lower(documents.c.title).in_([t.lower() for t in titles]),
                )
            )
        )
        .mappings()
        .all()
    )
    resolved = {row["title"].lower(): row["id"] for row in rows if row["title"]}
    for title in titles:
        await conn.execute(
            insert(document_links).values(
                id=new_uuid7(),
                tenant_id=tenant_id,
                source_document_id=document_id,
                target_document_id=resolved.get(title.lower()),
                target_title=title,
                link_type="wiki",
            )
        )


async def resolve_links_to_renamed_document(
    conn: AsyncConnection,
    *,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    new_title: str,
) -> None:
    if not new_title.strip():
        return
    await conn.execute(
        update(document_links)
        .where(
            document_links.c.tenant_id == tenant_id,
            func.lower(document_links.c.target_title) == new_title.strip().lower(),
        )
        .values(target_document_id=document_id)
    )


async def set_document_tags(
    conn: AsyncConnection,
    *,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    tag_names: list[str],
) -> None:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in tag_names:
        name = " ".join(raw.split()).strip()[:60]
        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(name)
        if len(cleaned) >= 50:
            break

    tag_ids: list[uuid.UUID] = []
    for name in cleaned:
        existing = (
            await conn.execute(
                select(tags.c.id).where(
                    tags.c.tenant_id == tenant_id,
                    func.lower(tags.c.name) == name.lower(),
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            tag_id = new_uuid7()
            await conn.execute(insert(tags).values(id=tag_id, tenant_id=tenant_id, name=name))
        else:
            tag_id = existing
        tag_ids.append(tag_id)

    await conn.execute(
        delete(document_tags).where(
            document_tags.c.tenant_id == tenant_id,
            document_tags.c.document_id == document_id,
        )
    )
    for tag_id in tag_ids:
        await conn.execute(
            insert(document_tags).values(
                tenant_id=tenant_id, document_id=document_id, tag_id=tag_id
            )
        )


async def get_document_tags(
    conn: AsyncConnection, tenant_id: uuid.UUID, document_id: uuid.UUID
) -> list[dict[str, Any]]:
    rows = (
        (
            await conn.execute(
                select(tags.c.id, tags.c.name, tags.c.color)
                .select_from(
                    document_tags.join(
                        tags,
                        (tags.c.id == document_tags.c.tag_id)
                        & (tags.c.tenant_id == document_tags.c.tenant_id),
                    )
                )
                .where(
                    document_tags.c.tenant_id == tenant_id,
                    document_tags.c.document_id == document_id,
                )
                .order_by(tags.c.name)
            )
        )
        .mappings()
        .all()
    )
    return [dict(row) for row in rows]


async def get_tags_for_documents(
    conn: AsyncConnection, tenant_id: uuid.UUID, document_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[dict[str, Any]]]:
    result: dict[uuid.UUID, list[dict[str, Any]]] = {doc_id: [] for doc_id in document_ids}
    if not document_ids:
        return result
    rows = (
        (
            await conn.execute(
                select(
                    document_tags.c.document_id,
                    tags.c.id,
                    tags.c.name,
                    tags.c.color,
                )
                .select_from(
                    document_tags.join(
                        tags,
                        (tags.c.id == document_tags.c.tag_id)
                        & (tags.c.tenant_id == document_tags.c.tenant_id),
                    )
                )
                .where(
                    document_tags.c.tenant_id == tenant_id,
                    document_tags.c.document_id.in_(document_ids),
                )
                .order_by(tags.c.name)
            )
        )
        .mappings()
        .all()
    )
    for row in rows:
        result.setdefault(row["document_id"], []).append(
            {"id": row["id"], "name": row["name"], "color": row["color"]}
        )
    return result


async def document_detail_dict(
    conn: AsyncConnection, tenant_id: uuid.UUID, document_id: uuid.UUID
) -> dict[str, Any] | None:
    row = (
        (
            await conn.execute(
                select(documents).where(
                    documents.c.id == document_id,
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                )
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        return None
    data = dict(row)
    data["content"] = normalize_content(data.get("content"))
    data["tags"] = await get_document_tags(conn, tenant_id, document_id)
    return data


async def ensure_space_exists(
    conn: AsyncConnection, tenant_id: uuid.UUID, space_id: uuid.UUID
) -> bool:
    row = (
        await conn.execute(
            select(spaces.c.id).where(
                spaces.c.id == space_id,
                spaces.c.tenant_id == tenant_id,
                spaces.c.deleted_at.is_(None),
            )
        )
    ).first()
    return row is not None


async def enqueue_outbox(
    conn: AsyncConnection,
    *,
    tenant_id: uuid.UUID,
    event_type: str,
    aggregate_type: str,
    aggregate_id: uuid.UUID,
    payload: dict[str, Any] | None = None,
) -> uuid.UUID:
    event_id = new_uuid7()
    await conn.execute(
        insert(outbox_events).values(
            id=event_id,
            tenant_id=tenant_id,
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            payload=payload or {},
        )
    )
    return event_id
