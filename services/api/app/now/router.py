from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import delete, func, insert, select

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.documents.schemas import DocumentSummary
from app.errors import ProblemException
from app.models import documents, pins
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}", tags=["now"])

MAX_PINS = 3


class NowResponse(BaseModel):
    pinned: list[DocumentSummary]
    recent: list[DocumentSummary]


@router.get("/now", response_model=NowResponse)
async def get_now(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> NowResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    summary_cols = (
        documents.c.id,
        documents.c.title,
        documents.c.version,
        documents.c.created_at,
        documents.c.updated_at,
        documents.c.space_id,
        documents.c.inbox,
    )
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        pinned_rows = (
            (
                await conn.execute(
                    select(*summary_cols)
                    .select_from(
                        pins.join(
                            documents,
                            (documents.c.id == pins.c.document_id)
                            & (documents.c.tenant_id == pins.c.tenant_id),
                        )
                    )
                    .where(
                        pins.c.tenant_id == tenant_id,
                        pins.c.user_id == principal.user_id,
                        documents.c.deleted_at.is_(None),
                    )
                    .order_by(pins.c.position, pins.c.created_at)
                )
            )
            .mappings()
            .all()
        )
        recent_rows = (
            (
                await conn.execute(
                    select(*summary_cols)
                    .where(
                        documents.c.tenant_id == tenant_id,
                        documents.c.deleted_at.is_(None),
                    )
                    .order_by(documents.c.updated_at.desc(), documents.c.id.desc())
                    .limit(10)
                )
            )
            .mappings()
            .all()
        )
    return NowResponse(
        pinned=[DocumentSummary.model_validate(dict(row)) for row in pinned_rows],
        recent=[DocumentSummary.model_validate(dict(row)) for row in recent_rows],
    )


@router.put("/documents/{document_id}/pin", status_code=204)
async def pin_document(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        doc_exists = (
            await conn.execute(
                select(documents.c.id).where(
                    documents.c.id == document_id,
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                )
            )
        ).first()
        if doc_exists is None:
            raise ProblemException(404, "document-not-found", "Document not found")
        existing = (
            await conn.execute(
                select(pins.c.document_id).where(
                    pins.c.tenant_id == tenant_id,
                    pins.c.user_id == principal.user_id,
                    pins.c.document_id == document_id,
                )
            )
        ).first()
        if existing is not None:
            return Response(status_code=204)
        count = (
            await conn.execute(
                select(func.count())
                .select_from(pins)
                .where(
                    pins.c.tenant_id == tenant_id,
                    pins.c.user_id == principal.user_id,
                )
            )
        ).scalar_one()
        if count >= MAX_PINS:
            raise ProblemException(
                409,
                "pin-limit",
                f"You can pin at most {MAX_PINS} notes in Now",
            )
        await conn.execute(
            insert(pins).values(
                tenant_id=tenant_id,
                user_id=principal.user_id,
                document_id=document_id,
                position=count,
            )
        )
    return Response(status_code=204)


@router.delete("/documents/{document_id}/pin", status_code=204)
async def unpin_document(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        await conn.execute(
            delete(pins).where(
                pins.c.tenant_id == tenant_id,
                pins.c.user_id == principal.user_id,
                pins.c.document_id == document_id,
            )
        )
    return Response(status_code=204)
