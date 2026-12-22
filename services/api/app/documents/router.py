from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import and_, delete, func, insert, or_, select, update

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.billing.plans import ensure_can_add_document
from app.documents.content import (
    content_from_plaintext,
    content_hash,
    derive_title,
    normalize_content,
)
from app.documents.markdown import document_to_markdown
from app.documents.plaintext import extract_plaintext
from app.documents.schemas import (
    BacklinkListResponse,
    CaptureRequest,
    DocumentContent,
    DocumentCreate,
    DocumentDetail,
    DocumentListResponse,
    DocumentSummary,
    DocumentSummaryUpdate,
    DocumentUpdate,
    RestoreRequest,
    TrashItem,
    TrashListResponse,
    VersionDetail,
    VersionListResponse,
    VersionSummary,
)
from app.documents.service import (
    document_detail_dict,
    enqueue_outbox,
    ensure_space_exists,
    get_tags_for_documents,
    resolve_links_to_renamed_document,
    set_document_tags,
    snapshot_version,
    sync_wiki_links,
)
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import (
    attachments,
    document_links,
    document_versions,
    documents,
    notifications,
    pins,
    reminders,
    spaces,
)
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}", tags=["documents"])


def _encode_cursor(updated_at: datetime, doc_id: uuid.UUID) -> str:
    raw = json.dumps(
        {"updated_at": updated_at.isoformat(), "id": str(doc_id)},
        separators=(",", ":"),
    ).encode()
    return base64.urlsafe_b64encode(raw).decode()


def _decode_cursor(value: str) -> tuple[datetime, uuid.UUID]:
    try:
        data = json.loads(base64.urlsafe_b64decode(value.encode()).decode())
        return datetime.fromisoformat(data["updated_at"]), uuid.UUID(data["id"])
    except Exception as exc:
        raise ProblemException(400, "invalid-cursor", "Invalid pagination cursor") from exc


def _detail(data: dict) -> DocumentDetail:
    return DocumentDetail.model_validate(data)


def _not_found() -> ProblemException:
    return ProblemException(404, "document-not-found", "Document not found")


async def _summary_rows(conn, tenant_id: uuid.UUID, rows: list[dict]) -> list[DocumentSummary]:
    tag_map = await get_tags_for_documents(conn, tenant_id, [row["id"] for row in rows])
    result = []
    for row in rows:
        item = dict(row)
        item.setdefault("space_id", None)
        item.setdefault("inbox", True)
        result.append(DocumentSummary.model_validate(item))
    _ = tag_map
    return result


@router.get("/documents", response_model=DocumentListResponse)
async def list_documents(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[str | None, Query()] = None,
    scope: Annotated[Literal["all", "inbox"], Query()] = "all",
    space_id: Annotated[uuid.UUID | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    archived: Annotated[Literal["exclude", "include", "only"], Query()] = "exclude",
    has_summary: Annotated[bool | None, Query()] = None,
    space_kind: Annotated[
        Literal["project", "area", "resource", "archive"] | None, Query()
    ] = None,
    space_status: Annotated[Literal["active", "paused", "completed"] | None, Query()] = None,
) -> DocumentListResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    stmt = select(
        documents.c.id,
        documents.c.title,
        documents.c.version,
        documents.c.created_at,
        documents.c.updated_at,
        documents.c.space_id,
        documents.c.inbox,
        documents.c.archived_at,
        documents.c.summary,
        documents.c.source_url,
    ).where(
        documents.c.tenant_id == tenant_id,
        documents.c.deleted_at.is_(None),
    )
    if archived == "exclude":
        stmt = stmt.where(documents.c.archived_at.is_(None))
    elif archived == "only":
        stmt = stmt.where(documents.c.archived_at.is_not(None))
    if scope == "inbox":
        stmt = stmt.where(documents.c.inbox.is_(True))
    if space_id is not None:
        stmt = stmt.where(documents.c.space_id == space_id)
    if space_kind is not None or space_status is not None:
        stmt = stmt.join(
            spaces,
            (spaces.c.id == documents.c.space_id)
            & (spaces.c.tenant_id == documents.c.tenant_id),
        )
        if space_kind is not None:
            stmt = stmt.where(spaces.c.kind == space_kind)
        if space_status is not None:
            stmt = stmt.where(spaces.c.status == space_status)
    if has_summary is True:
        stmt = stmt.where(
            documents.c.summary.is_not(None), func.length(func.trim(documents.c.summary)) > 0
        )
    elif has_summary is False:
        stmt = stmt.where(
            or_(documents.c.summary.is_(None), func.length(func.trim(documents.c.summary)) == 0)
        )
    if q is not None and q.strip():
        stmt = stmt.where(documents.c.title.ilike(f"%{q.strip()}%"))
    if cursor:
        cursor_ts, cursor_id = _decode_cursor(cursor)
        stmt = stmt.where(
            or_(
                documents.c.updated_at < cursor_ts,
                and_(
                    documents.c.updated_at == cursor_ts,
                    documents.c.id < cursor_id,
                ),
            )
        )
    stmt = stmt.order_by(documents.c.updated_at.desc(), documents.c.id.desc()).limit(limit + 1)
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        rows = (await conn.execute(stmt)).mappings().all()
    has_more = len(rows) > limit
    page = rows[:limit]
    next_cursor = (
        _encode_cursor(page[-1]["updated_at"], page[-1]["id"]) if has_more and page else None
    )
    return DocumentListResponse(
        items=[DocumentSummary.model_validate(dict(row)) for row in page],
        next_cursor=next_cursor,
    )


@router.post("/documents", response_model=DocumentDetail, status_code=201)
async def create_document(
    tenant_id: uuid.UUID,
    payload: DocumentCreate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> DocumentDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    content_model = payload.content or DocumentContent()
    content = content_model.normalized()
    plaintext = extract_plaintext(content)
    digest = content_hash(payload.title, content)
    doc_id = new_uuid7()
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        await ensure_can_add_document(conn, tenant_id)
        if payload.space_id is not None and not await ensure_space_exists(
            conn, tenant_id, payload.space_id
        ):
            raise ProblemException(404, "space-not-found", "Space not found")
        row = (
            (
                await conn.execute(
                    insert(documents)
                    .values(
                        id=doc_id,
                        tenant_id=tenant_id,
                        space_id=payload.space_id,
                        inbox=payload.space_id is None,
                        title=payload.title,
                        content=content,
                        plaintext=plaintext,
                        content_hash=digest,
                        summary=(payload.summary or "").strip() or None,
                        source_url=payload.source_url,
                        version=1,
                        created_by=principal.user_id,
                        updated_by=principal.user_id,
                    )
                    .returning(documents)
                )
            )
            .mappings()
            .first()
        )
        assert row is not None
        await snapshot_version(
            conn,
            tenant_id=tenant_id,
            document_id=doc_id,
            version=1,
            title=payload.title,
            content=content,
            plaintext=plaintext,
            digest=digest,
            user_id=principal.user_id,
            source="create",
        )
        await sync_wiki_links(
            conn,
            tenant_id=tenant_id,
            document_id=doc_id,
            plaintext=plaintext,
            content=content,
        )
        if payload.tag_names:
            await set_document_tags(
                conn,
                tenant_id=tenant_id,
                document_id=doc_id,
                tag_names=payload.tag_names,
            )
        await enqueue_outbox(
            conn,
            tenant_id=tenant_id,
            event_type="document.changed",
            aggregate_type="document",
            aggregate_id=doc_id,
            payload={"document_id": str(doc_id)},
        )
        detail = await document_detail_dict(conn, tenant_id, doc_id)
    assert detail is not None
    return _detail(detail)


@router.post("/capture", response_model=DocumentDetail, status_code=201)
async def quick_capture(
    tenant_id: uuid.UUID,
    payload: CaptureRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> DocumentDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    text = payload.text.strip()
    source_url = payload.source_url
    if not text and not source_url:
        raise ProblemException(422, "validation-error", "Capture text cannot be empty")
    if not text and source_url:
        text = source_url
    title = derive_title(text, payload.title)
    if not title and source_url:
        from urllib.parse import urlsplit

        title = urlsplit(source_url).netloc[:120]
    content = content_from_plaintext(text)
    plaintext = extract_plaintext(content)
    digest = content_hash(title, content)
    doc_id = new_uuid7()
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        await ensure_can_add_document(conn, tenant_id)
        if payload.space_id is not None and not await ensure_space_exists(
            conn, tenant_id, payload.space_id
        ):
            raise ProblemException(404, "space-not-found", "Space not found")
        await conn.execute(
            insert(documents).values(
                id=doc_id,
                tenant_id=tenant_id,
                space_id=payload.space_id,
                inbox=payload.space_id is None,
                title=title,
                content=content,
                plaintext=plaintext,
                content_hash=digest,
                source_url=source_url,
                version=1,
                created_by=principal.user_id,
                updated_by=principal.user_id,
            )
        )
        await snapshot_version(
            conn,
            tenant_id=tenant_id,
            document_id=doc_id,
            version=1,
            title=title,
            content=content,
            plaintext=plaintext,
            digest=digest,
            user_id=principal.user_id,
            source="capture",
        )
        await sync_wiki_links(
            conn,
            tenant_id=tenant_id,
            document_id=doc_id,
            plaintext=plaintext,
            content=content,
        )
        if payload.tag_names:
            await set_document_tags(
                conn,
                tenant_id=tenant_id,
                document_id=doc_id,
                tag_names=payload.tag_names,
            )
        await enqueue_outbox(
            conn,
            tenant_id=tenant_id,
            event_type="document.changed",
            aggregate_type="document",
            aggregate_id=doc_id,
            payload={"document_id": str(doc_id)},
        )
        detail = await document_detail_dict(conn, tenant_id, doc_id)
    assert detail is not None
    return _detail(detail)


@router.get("/trash", response_model=TrashListResponse)
async def list_trash(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> TrashListResponse:
    """List soft-deleted notes for this workspace, newest deletion first."""
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    stmt = (
        select(
            documents.c.id,
            documents.c.title,
            documents.c.version,
            documents.c.created_at,
            documents.c.updated_at,
            documents.c.space_id,
            documents.c.inbox,
            documents.c.deleted_at,
        )
        .where(
            documents.c.tenant_id == tenant_id,
            documents.c.deleted_at.is_not(None),
        )
        .order_by(documents.c.deleted_at.desc(), documents.c.id.desc())
        .limit(limit)
    )
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        rows = (await conn.execute(stmt)).mappings().all()
    return TrashListResponse(items=[TrashItem.model_validate(dict(row)) for row in rows])


@router.post("/documents/{document_id}/restore", response_model=DocumentDetail)
async def restore_deleted_document(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> DocumentDetail:
    """Restore a soft-deleted note from Trash. Restoring a live note is a no-op."""
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    select(documents.c.id, documents.c.deleted_at)
                    .where(
                        documents.c.id == document_id,
                        documents.c.tenant_id == tenant_id,
                    )
                    .with_for_update()
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            raise _not_found()
        if row["deleted_at"] is not None:
            await conn.execute(
                update(documents)
                .where(
                    documents.c.id == document_id,
                    documents.c.tenant_id == tenant_id,
                )
                .values(
                    deleted_at=None,
                    updated_at=func.now(),
                    updated_by=principal.user_id,
                )
            )
            await enqueue_outbox(
                conn,
                tenant_id=tenant_id,
                event_type="document.changed",
                aggregate_type="document",
                aggregate_id=document_id,
                payload={"document_id": str(document_id)},
            )
        detail = await document_detail_dict(conn, tenant_id, document_id)
    if detail is None:
        raise _not_found()
    return _detail(detail)


@router.delete("/trash/{document_id}", status_code=204)
async def purge_trashed_document(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    """Permanently delete a note that is already in Trash.

    Removes the document row and everything that belongs only to it
    (versions, tags, chunks, realtime state, pins, reminders, attachments and
    their stored objects). Links from other notes to this note become
    unresolved (target cleared) so their link text remains. Tenant-scoped
    outbox cleanup is queued for the search projection.
    """
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    storage = getattr(request.app.state, "s3_storage", None)
    object_keys: list[str] = []
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            await conn.execute(
                select(documents.c.id)
                .where(
                    documents.c.id == document_id,
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_not(None),
                )
                .with_for_update()
            )
        ).first()
        if row is None:
            raise _not_found()
        attachment_rows = (
            await conn.execute(
                select(attachments.c.s3_key, attachments.c.preview_key).where(
                    attachments.c.tenant_id == tenant_id,
                    attachments.c.document_id == document_id,
                )
            )
        ).all()
        object_keys = [key for key, preview in attachment_rows if key]
        object_keys.extend(preview for _, preview in attachment_rows if preview)
        reminder_ids = select(reminders.c.id).where(
            reminders.c.tenant_id == tenant_id,
            reminders.c.document_id == document_id,
        )
        await conn.execute(
            delete(notifications).where(
                notifications.c.tenant_id == tenant_id,
                notifications.c.reminder_id.in_(reminder_ids),
            )
        )
        await conn.execute(
            delete(reminders).where(
                reminders.c.tenant_id == tenant_id,
                reminders.c.document_id == document_id,
            )
        )
        await conn.execute(
            delete(attachments).where(
                attachments.c.tenant_id == tenant_id,
                attachments.c.document_id == document_id,
            )
        )
        await conn.execute(
            update(document_links)
            .where(
                document_links.c.tenant_id == tenant_id,
                document_links.c.target_document_id == document_id,
            )
            .values(target_document_id=None)
        )
        await enqueue_outbox(
            conn,
            tenant_id=tenant_id,
            event_type="document.deleted",
            aggregate_type="document",
            aggregate_id=document_id,
            payload={"document_id": str(document_id)},
        )
        await conn.execute(
            delete(documents).where(
                documents.c.tenant_id == tenant_id,
                documents.c.id == document_id,
            )
        )
    if storage is not None:
        for key in object_keys:
            storage.delete_object(key)
    return Response(status_code=204)


@router.get("/documents/{document_id}", response_model=DocumentDetail)
async def get_document(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> DocumentDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        detail = await document_detail_dict(conn, tenant_id, document_id)
    if detail is None:
        raise _not_found()
    return _detail(detail)


@router.patch("/documents/{document_id}", response_model=DocumentDetail)
async def update_document(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    payload: DocumentUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> DocumentDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        current = (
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
        if current is None:
            raise _not_found()
        if current["version"] != payload.expected_version:
            raise ProblemException(
                409,
                "version-conflict",
                "The document changed since you loaded it",
                current_version=current["version"],
            )

        if "space_id" in payload.model_fields_set:
            if payload.space_id is not None and not await ensure_space_exists(
                conn, tenant_id, payload.space_id
            ):
                raise ProblemException(404, "space-not-found", "Space not found")

        new_title = payload.title if payload.title is not None else current["title"]
        new_content = (
            payload.content.normalized()
            if payload.content is not None
            else current["content"]
        )
        new_plaintext = (
            extract_plaintext(new_content) if payload.content is not None else current["plaintext"]
        )
        new_digest = content_hash(new_title, new_content)
        content_changed = new_digest != current["content_hash"]

        values: dict = {
            "updated_by": principal.user_id,
            "updated_at": func.now(),
        }
        if new_title != current["title"]:
            values["title"] = new_title
        if content_changed:
            values.update(
                {
                    "title": new_title,
                    "content": new_content,
                    "plaintext": new_plaintext,
                    "content_hash": new_digest,
                    "version": current["version"] + 1,
                }
            )
        if "space_id" in payload.model_fields_set:
            values["space_id"] = payload.space_id
            values["inbox"] = payload.space_id is None
        if "summary" in payload.model_fields_set:
            values["summary"] = (payload.summary or "").strip() or None
        if "source_url" in payload.model_fields_set:
            values["source_url"] = payload.source_url
        if payload.archived is not None:
            values["archived_at"] = func.now() if payload.archived else None

        await conn.execute(
            update(documents)
            .where(
                documents.c.id == document_id,
                documents.c.tenant_id == tenant_id,
            )
            .values(**values)
        )

        if content_changed:
            await snapshot_version(
                conn,
                tenant_id=tenant_id,
                document_id=document_id,
                version=current["version"] + 1,
                title=new_title,
                content=new_content,
                plaintext=new_plaintext,
                digest=new_digest,
                user_id=principal.user_id,
                source=payload.save_source,
            )
        if payload.content is not None:
            await sync_wiki_links(
                conn,
                tenant_id=tenant_id,
                document_id=document_id,
                plaintext=new_plaintext,
                content=new_content,
            )
        if new_title != current["title"]:
            await resolve_links_to_renamed_document(
                conn,
                tenant_id=tenant_id,
                document_id=document_id,
                new_title=new_title,
            )
        if payload.tag_names is not None:
            await set_document_tags(
                conn,
                tenant_id=tenant_id,
                document_id=document_id,
                tag_names=payload.tag_names,
            )
        await enqueue_outbox(
            conn,
            tenant_id=tenant_id,
            event_type="document.changed",
            aggregate_type="document",
            aggregate_id=document_id,
            payload={"document_id": str(document_id)},
        )
        detail = await document_detail_dict(conn, tenant_id, document_id)
    assert detail is not None
    return _detail(detail)


@router.get("/documents/{document_id}/export/markdown")
async def export_document_markdown(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        detail = await document_detail_dict(conn, tenant_id, document_id)
    if detail is None:
        raise _not_found()
    markdown = document_to_markdown(
        title=str(detail.get("title") or ""),
        content=normalize_content(detail.get("content")),
        summary=detail.get("summary"),
        source_url=detail.get("source_url"),
    )
    raw_title = str(detail.get("title") or "note")
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in raw_title)[:60]
    filename = f"{(safe or 'note').strip('-') or 'note'}.md"
    return Response(
        content=markdown,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/documents/{document_id}/summary", response_model=DocumentDetail)
async def update_document_summary(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    payload: DocumentSummaryUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> DocumentDetail:
    """Set or clear the note's distillation summary/key-points without a version conflict."""
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        updated = (
            await conn.execute(
                update(documents)
                .where(
                    documents.c.id == document_id,
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                )
                .values(
                    summary=payload.summary.strip() or None,
                    updated_by=principal.user_id,
                    updated_at=func.now(),
                )
                .returning(documents.c.id)
            )
        ).first()
        if updated is None:
            raise _not_found()
        detail = await document_detail_dict(conn, tenant_id, document_id)
    if detail is None:
        raise _not_found()
    return _detail(detail)


@router.delete("/documents/{document_id}", status_code=204)
async def delete_document(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            await conn.execute(
                update(documents)
                .where(
                    documents.c.id == document_id,
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                )
                .values(
                    deleted_at=func.now(),
                    updated_at=func.now(),
                    updated_by=principal.user_id,
                    version=documents.c.version + 1,
                )
                .returning(documents.c.id)
            )
        ).first()
        if row is None:
            raise _not_found()
        await conn.execute(
            delete(pins).where(
                pins.c.tenant_id == tenant_id,
                pins.c.document_id == document_id,
            )
        )
        await enqueue_outbox(
            conn,
            tenant_id=tenant_id,
            event_type="document.deleted",
            aggregate_type="document",
            aggregate_id=document_id,
            payload={"document_id": str(document_id)},
        )
    return Response(status_code=204)


@router.get("/documents/{document_id}/versions", response_model=VersionListResponse)
async def list_versions(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> VersionListResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        exists = (
            await conn.execute(
                select(documents.c.id).where(
                    documents.c.id == document_id,
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                )
            )
        ).first()
        if exists is None:
            raise _not_found()
        rows = (
            (
                await conn.execute(
                    select(
                        document_versions.c.id,
                        document_versions.c.version,
                        document_versions.c.title,
                        document_versions.c.source,
                        document_versions.c.created_by,
                        document_versions.c.created_at,
                    )
                    .where(
                        document_versions.c.tenant_id == tenant_id,
                        document_versions.c.document_id == document_id,
                    )
                    .order_by(document_versions.c.version.desc())
                )
            )
            .mappings()
            .all()
        )
    return VersionListResponse(items=[VersionSummary.model_validate(dict(row)) for row in rows])


@router.get(
    "/documents/{document_id}/versions/{version}",
    response_model=VersionDetail,
)
async def get_version(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    version: int,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> VersionDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    select(document_versions).where(
                        document_versions.c.tenant_id == tenant_id,
                        document_versions.c.document_id == document_id,
                        document_versions.c.version == version,
                    )
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        raise ProblemException(404, "version-not-found", "Version not found")
    data = dict(row)
    data["content"] = normalize_content(data.get("content"))
    return VersionDetail.model_validate(data)


@router.post(
    "/documents/{document_id}/versions/{version}/restore",
    response_model=DocumentDetail,
)
async def restore_version(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    version: int,
    payload: RestoreRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> DocumentDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        current = (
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
        if current is None:
            raise _not_found()
        if current["version"] != payload.expected_version:
            raise ProblemException(
                409,
                "version-conflict",
                "The document changed since you loaded it",
                current_version=current["version"],
            )
        target = (
            (
                await conn.execute(
                    select(document_versions).where(
                        document_versions.c.tenant_id == tenant_id,
                        document_versions.c.document_id == document_id,
                        document_versions.c.version == version,
                    )
                )
            )
            .mappings()
            .first()
        )
        if target is None:
            raise ProblemException(404, "version-not-found", "Version not found")
        new_title = target["title"]
        new_content = normalize_content(target["content"])
        new_plaintext = extract_plaintext(new_content)
        new_digest = content_hash(new_title, new_content)
        new_version = current["version"] + 1
        await conn.execute(
            update(documents)
            .where(
                documents.c.id == document_id,
                documents.c.tenant_id == tenant_id,
            )
            .values(
                title=new_title,
                content=new_content,
                plaintext=new_plaintext,
                content_hash=new_digest,
                version=new_version,
                updated_by=principal.user_id,
                updated_at=func.now(),
            )
        )
        await snapshot_version(
            conn,
            tenant_id=tenant_id,
            document_id=document_id,
            version=new_version,
            title=new_title,
            content=new_content,
            plaintext=new_plaintext,
            digest=new_digest,
            user_id=principal.user_id,
            source="restore",
        )
        await sync_wiki_links(
            conn,
            tenant_id=tenant_id,
            document_id=document_id,
            plaintext=new_plaintext,
            content=new_content,
        )
        await resolve_links_to_renamed_document(
            conn,
            tenant_id=tenant_id,
            document_id=document_id,
            new_title=new_title,
        )
        detail = await document_detail_dict(conn, tenant_id, document_id)
    assert detail is not None
    return _detail(detail)


@router.get(
    "/documents/{document_id}/backlinks",
    response_model=BacklinkListResponse,
)
async def get_backlinks(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> BacklinkListResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        exists = (
            await conn.execute(
                select(documents.c.id).where(
                    documents.c.id == document_id,
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                )
            )
        ).first()
        if exists is None:
            raise _not_found()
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
                    )
                    .select_from(
                        document_links.join(
                            documents,
                            (documents.c.id == document_links.c.source_document_id)
                            & (documents.c.tenant_id == document_links.c.tenant_id),
                        )
                    )
                    .where(
                        document_links.c.tenant_id == tenant_id,
                        document_links.c.target_document_id == document_id,
                        documents.c.deleted_at.is_(None),
                        documents.c.id != document_id,
                    )
                    .distinct()
                    .order_by(documents.c.updated_at.desc())
                )
            )
            .mappings()
            .all()
        )
    return BacklinkListResponse(items=[DocumentSummary.model_validate(dict(row)) for row in rows])
