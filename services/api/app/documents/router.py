from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import and_, func, insert, or_, select, update

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.documents.plaintext import extract_plaintext
from app.documents.schemas import (
    DocumentContent,
    DocumentCreate,
    DocumentDetail,
    DocumentListResponse,
    DocumentSummary,
    DocumentUpdate,
)
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import documents
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/documents", tags=["documents"])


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


def _detail(row) -> DocumentDetail:
    return DocumentDetail.model_validate(dict(row))


def _not_found() -> ProblemException:
    return ProblemException(404, "document-not-found", "Document not found")


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = Query(default=None),
) -> DocumentListResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    stmt = select(
        documents.c.id,
        documents.c.title,
        documents.c.version,
        documents.c.created_at,
        documents.c.updated_at,
    ).where(
        documents.c.tenant_id == tenant_id,
        documents.c.deleted_at.is_(None),
    )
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


@router.post("", response_model=DocumentDetail, status_code=201)
async def create_document(
    tenant_id: uuid.UUID,
    payload: DocumentCreate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> DocumentDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    content_model = payload.content or DocumentContent()
    content = content_model.model_dump(mode="json")
    plaintext = extract_plaintext(content)
    doc_id = new_uuid7()
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    insert(documents)
                    .values(
                        id=doc_id,
                        tenant_id=tenant_id,
                        title=payload.title,
                        content=content,
                        plaintext=plaintext,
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
    return _detail(row)


@router.get("/{document_id}", response_model=DocumentDetail)
async def get_document(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> DocumentDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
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
        raise _not_found()
    return _detail(row)


@router.patch("/{document_id}", response_model=DocumentDetail)
async def update_document(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    payload: DocumentUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> DocumentDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    values: dict = {
        "updated_by": principal.user_id,
        "updated_at": func.now(),
        "version": documents.c.version + 1,
    }
    if payload.title is not None:
        values["title"] = payload.title
    if payload.content is not None:
        content = payload.content.model_dump(mode="json")
        values["content"] = content
        values["plaintext"] = extract_plaintext(content)

    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    update(documents)
                    .where(
                        documents.c.id == document_id,
                        documents.c.tenant_id == tenant_id,
                        documents.c.deleted_at.is_(None),
                        documents.c.version == payload.expected_version,
                    )
                    .values(**values)
                    .returning(documents)
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            current = (
                await conn.execute(
                    select(documents.c.version).where(
                        documents.c.id == document_id,
                        documents.c.tenant_id == tenant_id,
                        documents.c.deleted_at.is_(None),
                    )
                )
            ).first()
            if current is None:
                raise _not_found()
            raise ProblemException(
                409,
                "version-conflict",
                "The document changed since you loaded it",
                current_version=current[0],
            )
    return _detail(row)


@router.delete("/{document_id}", status_code=204)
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
    return Response(status_code=204)
