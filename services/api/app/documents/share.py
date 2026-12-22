"""Read-only note share links (PARA/CODE Express)."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text, update

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import document_share_links, documents
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/documents/{document_id}", tags=["share"])
public_router = APIRouter(prefix="/v1/share", tags=["share"])


class ShareLinkCreate(BaseModel):
    expires_in_days: int | None = Field(default=30, ge=1, le=365)


class ShareLinkOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    token: str | None = None
    path: str | None = None


class ShareLinkList(BaseModel):
    items: list[ShareLinkOut]


class SharedDocumentOut(BaseModel):
    title: str
    content: dict[str, Any]
    plaintext: str
    summary: str | None = None
    source_url: str | None = None
    updated_at: datetime


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def _ensure_document(conn, tenant_id: uuid.UUID, document_id: uuid.UUID) -> None:  # noqa: ANN001
    row = (
        await conn.execute(
            select(documents.c.id).where(
                documents.c.id == document_id,
                documents.c.tenant_id == tenant_id,
                documents.c.deleted_at.is_(None),
            )
        )
    ).first()
    if row is None:
        raise ProblemException(404, "document-not-found", "Document not found")


@router.get("/share-links", response_model=ShareLinkList)
async def list_share_links(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> ShareLinkList:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        await _ensure_document(conn, tenant_id, document_id)
        rows = (
            (
                await conn.execute(
                    select(
                        document_share_links.c.id,
                        document_share_links.c.created_at,
                        document_share_links.c.expires_at,
                        document_share_links.c.revoked_at,
                    )
                    .where(
                        document_share_links.c.tenant_id == tenant_id,
                        document_share_links.c.document_id == document_id,
                    )
                    .order_by(document_share_links.c.created_at.desc())
                )
            )
            .mappings()
            .all()
        )
    return ShareLinkList(items=[ShareLinkOut.model_validate(dict(row)) for row in rows])


@router.post("/share-links", response_model=ShareLinkOut, status_code=201)
async def create_share_link(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    payload: ShareLinkCreate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> ShareLinkOut:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    token = secrets.token_urlsafe(32)
    link_id = new_uuid7()
    expires_at = (
        datetime.now(UTC) + timedelta(days=payload.expires_in_days)
        if payload.expires_in_days
        else None
    )
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        await _ensure_document(conn, tenant_id, document_id)
        row = (
            (
                await conn.execute(
                    document_share_links.insert()
                    .values(
                        id=link_id,
                        tenant_id=tenant_id,
                        document_id=document_id,
                        token_hash=_hash_token(token),
                        created_by=principal.user_id,
                        expires_at=expires_at,
                    )
                    .returning(
                        document_share_links.c.id,
                        document_share_links.c.created_at,
                        document_share_links.c.expires_at,
                        document_share_links.c.revoked_at,
                    )
                )
            )
            .mappings()
            .one()
        )
    return ShareLinkOut(
        **dict(row), token=token, path=f"/share/{token}"
    )


@router.delete("/share-links/{link_id}", status_code=204)
async def revoke_share_link(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    link_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
):
    from fastapi import Response

    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            await conn.execute(
                update(document_share_links)
                .where(
                    document_share_links.c.id == link_id,
                    document_share_links.c.tenant_id == tenant_id,
                    document_share_links.c.document_id == document_id,
                    document_share_links.c.revoked_at.is_(None),
                )
                .values(revoked_at=func.now())
                .returning(document_share_links.c.id)
            )
        ).first()
    if row is None:
        raise ProblemException(404, "share-link-not-found", "Share link not found")
    return Response(status_code=204)


@public_router.get("/{token}", response_model=SharedDocumentOut)
async def get_shared_document(token: str, request: Request) -> SharedDocumentOut:
    if len(token) < 20 or len(token) > 200:
        raise ProblemException(404, "share-not-found", "Shared note not found")
    engine = get_engine(request)
    try:
        async with engine.connect() as conn:
            payload = await conn.scalar(
                text("SELECT fetch_shared_document(:hash)"),
                {"hash": _hash_token(token)},
            )
    except Exception as exc:  # noqa: BLE001
        raise ProblemException(404, "share-not-found", "Shared note not found") from exc
    if not payload:
        raise ProblemException(404, "share-not-found", "Shared note not found")
    return SharedDocumentOut.model_validate(payload)
