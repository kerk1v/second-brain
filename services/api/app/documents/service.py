from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import delete, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from app.documents.content import extract_content_links, extract_wiki_links, normalize_content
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


def _parse_uuid(value: str | None) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError):
        return None


async def sync_wiki_links(
    conn: AsyncConnection,
    *,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    plaintext: str,
    content: dict[str, Any] | None = None,
) -> None:
    """Sync outgoing wiki links from inline wikiLink nodes and [[Title]] text.

    Nodes with a known ``documentId`` link directly to that document (validated
    to be a live document in the tenant); links without one resolve by exact
    title. Unresolved links are stored with a null target so the graph can
    show ghost nodes in the local view.
    """
    await conn.execute(
        delete(document_links).where(
            document_links.c.tenant_id == tenant_id,
            document_links.c.source_document_id == document_id,
            document_links.c.link_type == "wiki",
        )
    )
    node_links = extract_content_links(content) if content is not None else []
    titles = extract_wiki_links(plaintext)

    by_id: dict[uuid.UUID, str] = {}
    by_title: dict[str, str] = {}
    for link in node_links:
        target_uuid = _parse_uuid(link.get("document_id"))
        title = str(link.get("title") or "")
        if target_uuid is not None:
            by_id.setdefault(target_uuid, title)
        elif title:
            by_title.setdefault(title.lower(), title)
    for title in titles:
        key = title.lower()
        if key not in by_title:
            by_title[key] = title

    candidate_ids = set(by_id)
    candidate_titles = set(by_title)
    rows: list[Any] = []
    if candidate_ids or candidate_titles:
        clauses = []
        if candidate_ids:
            clauses.append(documents.c.id.in_(candidate_ids))
        if candidate_titles:
            clauses.append(func.lower(documents.c.title).in_(candidate_titles))
        query = select(
            documents.c.id,
            documents.c.title,
            documents.c.space_id,
            documents.c.updated_at,
        ).where(
            documents.c.tenant_id == tenant_id,
            documents.c.deleted_at.is_(None),
            or_(*clauses) if len(clauses) > 1 else clauses[0],
        )
        rows = (await conn.execute(query)).mappings().all()
    live_by_id = {row["id"]: row["title"] for row in rows}
    live_by_title: dict[str, list[Any]] = {}
    for row in rows:
        if isinstance(row["title"], str) and row["title"]:
            live_by_title.setdefault(row["title"].lower(), []).append(row)

    source_row = (
        await conn.execute(
            select(documents.c.space_id).where(
                documents.c.id == document_id,
                documents.c.tenant_id == tenant_id,
            )
        )
    ).first()
    source_space_id = source_row[0] if source_row else None

    def pick_title(key: str) -> Any:
        """Deterministic title match across spaces (ADR 0043).

        Prefer the source note's own space (Inbox is its own space), then the
        most recently updated note, then the highest document id.
        """
        candidates = live_by_title.get(key)
        if not candidates:
            return None
        return min(
            candidates,
            key=lambda row: (
                0 if row["space_id"] == source_space_id else 1,
                -(row["updated_at"].timestamp() if row["updated_at"] else 0.0),
                -(
                    row["id"].int
                    if hasattr(row["id"], "int")
                    else int(str(row["id"]).replace("-", ""), 16)
                ),
            ),
        )

    entries: dict[tuple[str | None, str], dict[str, Any]] = {}

    def add_entry(target_id: uuid.UUID | None, title: str) -> None:
        cleaned = " ".join(title.split()).strip()[:200]
        if not cleaned:
            return
        key = (str(target_id) if target_id else None, cleaned.lower())
        if key in entries:
            return
        entries[key] = {
            "target_document_id": target_id,
            "target_title": cleaned,
        }

    for target_uuid, title in by_id.items():
        if target_uuid in live_by_id:
            add_entry(target_uuid, title or live_by_id[target_uuid])
        elif title:
            match = pick_title(title.lower())
            add_entry(
                match["id"] if match else None,
                match["title"] if match else title,
            )
    for key, title in by_title.items():
        match = pick_title(key)
        add_entry(
            match["id"] if match else None,
            match["title"] if match else title,
        )

    for entry in entries.values():
        await conn.execute(
            insert(document_links).values(
                id=new_uuid7(),
                tenant_id=tenant_id,
                source_document_id=document_id,
                target_document_id=entry["target_document_id"],
                target_title=entry["target_title"],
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
            or_(
                document_links.c.target_document_id.is_(None),
                document_links.c.target_document_id == document_id,
            ),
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
