from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, insert, select, update

from app.attachments.extract import is_summarizable_content_type
from app.attachments.policy import (
    ACTIVE_CONTENT_MIME_TYPES,
    ALLOWED_MIME_TYPES,
    INLINE_DISPLAY_MIME_TYPES,
    attachment_s3_key,
    normalize_content_type,
    resolve_content_type,
    sanitize_filename,
)
from app.attachments.storage import StorageLike
from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.documents.service import enqueue_outbox
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import attachments, documents
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/attachments", tags=["attachments"])


class PresignRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=300)
    content_type: str = Field(default="", max_length=200)
    size_bytes: int = Field(ge=1)
    document_id: uuid.UUID | None = None


class PresignResponse(BaseModel):
    attachment_id: uuid.UUID
    upload_url: str
    headers: dict[str, str]
    expires_in: int


class ConfirmRequest(BaseModel):
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{64}$")


class AttachmentOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID | None = None
    filename: str
    content_type: str
    size_bytes: int
    status: str
    sha256: str | None = None
    summary: str | None = None
    summary_status: str = "none"
    summary_provider: str | None = None
    summary_model: str | None = None
    summary_generated_at: datetime | None = None
    summarizable: bool = False
    created_at: datetime
    download_url: str | None = None
    preview_url: str | None = None


def _storage(request: Request) -> StorageLike:
    storage = getattr(request.app.state, "s3_storage", None)
    if storage is None:
        raise ProblemException(
            503,
            "storage-not-configured",
            "Object storage is not configured",
        )
    return storage


def _attachment_out(row: dict[str, Any], request: Request) -> AttachmentOut:
    settings = request.app.state.settings
    storage = getattr(request.app.state, "s3_storage", None)
    download_url = None
    preview_url = None
    if storage is not None and row["status"] == "ready":
        inline = row["content_type"] in INLINE_DISPLAY_MIME_TYPES
        download_url = storage.presign_get(
            row["s3_key"],
            settings.s3_presign_ttl_seconds,
            filename=row["filename"],
            content_type=row["content_type"],
            inline=inline,
        )
        if row.get("preview_key"):
            preview_url = storage.presign_get(
                row["preview_key"],
                settings.s3_presign_ttl_seconds,
                filename="preview.png",
                content_type="image/png",
                inline=True,
            )
    data = dict(row)
    data["download_url"] = download_url
    data["preview_url"] = preview_url
    data["summary_status"] = data.get("summary_status") or "none"
    data["summarizable"] = bool(
        data.get("status") == "ready"
        and is_summarizable_content_type(str(data.get("content_type") or ""))
    )
    return AttachmentOut.model_validate(data)


async def _quota_bytes(conn, tenant_id: uuid.UUID, default_quota: int) -> int:
    from app.billing.plans import storage_quota_bytes

    try:
        return await storage_quota_bytes(conn, tenant_id)
    except Exception:  # noqa: BLE001
        return default_quota


async def _used_bytes(conn, tenant_id: uuid.UUID) -> int:
    from app.billing.plans import owned_usage_for_tenant

    usage = await owned_usage_for_tenant(conn, tenant_id)
    return int(usage["storage_bytes"])


@router.post("/presign", response_model=PresignResponse, status_code=201)
async def presign_upload(
    tenant_id: uuid.UUID,
    payload: PresignRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> PresignResponse:
    engine = get_engine(request)
    settings = request.app.state.settings
    storage = _storage(request)
    await authorize_workspace(engine, principal, tenant_id, "member")

    content_type = resolve_content_type(payload.content_type, payload.filename)
    if content_type is None:
        raise ProblemException(
            415,
            "unsupported-media-type",
            "This file type is not allowed",
        )
    if payload.size_bytes > settings.attachment_max_bytes:
        raise ProblemException(
            413,
            "attachment-too-large",
            f"Attachments are limited to {settings.attachment_max_bytes} bytes",
        )

    attachment_id = new_uuid7()
    safe_name = sanitize_filename(payload.filename)
    key = attachment_s3_key(str(tenant_id), str(attachment_id), safe_name)
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        if payload.document_id is not None:
            doc_exists = (
                await conn.execute(
                    select(documents.c.id).where(
                        documents.c.id == payload.document_id,
                        documents.c.tenant_id == tenant_id,
                        documents.c.deleted_at.is_(None),
                    )
                )
            ).first()
            if doc_exists is None:
                raise ProblemException(404, "document-not-found", "Document not found")
        quota = await _quota_bytes(conn, tenant_id, settings.tenant_storage_quota_bytes)
        used = await _used_bytes(conn, tenant_id)
        if used + payload.size_bytes > quota:
            raise ProblemException(
                409,
                "storage-quota-exceeded",
                "Your workspaces have reached the storage quota",
            )
        await conn.execute(
            insert(attachments).values(
                id=attachment_id,
                tenant_id=tenant_id,
                document_id=payload.document_id,
                s3_key=key,
                filename=safe_name,
                content_type=content_type,
                size_bytes=payload.size_bytes,
                status="pending",
                created_by=principal.user_id,
            )
        )
    upload_url = storage.presign_put(key, content_type, settings.s3_presign_ttl_seconds)
    return PresignResponse(
        attachment_id=attachment_id,
        upload_url=upload_url,
        headers={"Content-Type": content_type},
        expires_in=settings.s3_presign_ttl_seconds,
    )


@router.post("/{attachment_id}/confirm", response_model=AttachmentOut)
async def confirm_upload(
    tenant_id: uuid.UUID,
    attachment_id: uuid.UUID,
    payload: ConfirmRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> AttachmentOut:
    engine = get_engine(request)
    settings = request.app.state.settings
    storage = _storage(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    select(attachments).where(
                        attachments.c.id == attachment_id,
                        attachments.c.tenant_id == tenant_id,
                        attachments.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        raise ProblemException(404, "attachment-not-found", "Attachment not found")
    if row["status"] == "ready":
        return _attachment_out(dict(row), request)
    if row["status"] != "pending":
        raise ProblemException(409, "attachment-state", "Attachment cannot be confirmed")

    head = storage.head_object(row["s3_key"])
    if head is None:
        raise ProblemException(400, "upload-not-found", "Uploaded object was not found")

    failure: tuple[int, str, str] | None = None
    if int(head["size"]) != int(row["size_bytes"]):
        failure = (422, "size-mismatch", "Uploaded size does not match")
    else:
        head_type = normalize_content_type(str(head.get("content_type") or ""))
        if head_type and head_type != row["content_type"]:
            failure = (422, "content-type-mismatch", "Uploaded content type does not match")
        elif int(row["size_bytes"]) > settings.attachment_max_bytes:
            failure = (413, "attachment-too-large", "Attachment is too large")

    if failure is not None:
        status, code, detail = failure
        async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
            await conn.execute(
                update(attachments)
                .where(
                    attachments.c.id == attachment_id,
                    attachments.c.tenant_id == tenant_id,
                )
                .values(status="failed", updated_at=func.now())
            )
        raise ProblemException(status, code, detail)

    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        updated = (
            (
                await conn.execute(
                    update(attachments)
                    .where(
                        attachments.c.id == attachment_id,
                        attachments.c.tenant_id == tenant_id,
                        attachments.c.status == "pending",
                    )
                    .values(
                        status="ready",
                        sha256=payload.sha256.lower() if payload.sha256 else None,
                        updated_at=func.now(),
                    )
                    .returning(attachments)
                )
            )
            .mappings()
            .first()
        )
        if updated is None:
            raise ProblemException(409, "attachment-state", "Attachment cannot be confirmed")
        await enqueue_outbox(
            conn,
            tenant_id=tenant_id,
            event_type="attachment.ready",
            aggregate_type="attachment",
            aggregate_id=attachment_id,
            payload={"attachment_id": str(attachment_id)},
        )
    return _attachment_out(dict(updated), request)


@router.get("", response_model=list[AttachmentOut])
async def list_attachments(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    document_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[AttachmentOut]:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    stmt = select(attachments).where(
        attachments.c.tenant_id == tenant_id,
        attachments.c.deleted_at.is_(None),
    )
    if document_id is not None:
        stmt = stmt.where(attachments.c.document_id == document_id)
    stmt = stmt.order_by(attachments.c.created_at.desc())
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        rows = (await conn.execute(stmt)).mappings().all()
    return [_attachment_out(dict(row), request) for row in rows]


@router.get("/{attachment_id}", response_model=AttachmentOut)
async def get_attachment(
    tenant_id: uuid.UUID,
    attachment_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> AttachmentOut:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    select(attachments).where(
                        attachments.c.id == attachment_id,
                        attachments.c.tenant_id == tenant_id,
                        attachments.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        raise ProblemException(404, "attachment-not-found", "Attachment not found")
    return _attachment_out(dict(row), request)


@router.put("/{attachment_id}/content", status_code=204)
async def upload_attachment_content(
    tenant_id: uuid.UUID,
    attachment_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    """Authenticated upload fallback: store bytes through the API.

    Used when a browser cannot upload directly to the presigned object-storage
    URL (for example blocked CORS on the bucket). The row must be pending and
    the payload must match the declared size and content type.
    """
    engine = get_engine(request)
    settings = request.app.state.settings
    storage = _storage(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    select(attachments).where(
                        attachments.c.id == attachment_id,
                        attachments.c.tenant_id == tenant_id,
                        attachments.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        raise ProblemException(404, "attachment-not-found", "Attachment not found")
    if row["status"] != "pending":
        raise ProblemException(409, "attachment-state", "Attachment cannot be uploaded")
    declared_type = normalize_content_type(str(row["content_type"]))
    request_type = normalize_content_type(request.headers.get("content-type") or "")
    if request_type and request_type != declared_type:
        raise ProblemException(
            422, "content-type-mismatch", "Uploaded content type does not match"
        )
    data = await request.body()
    if len(data) > settings.attachment_max_bytes:
        raise ProblemException(
            413,
            "attachment-too-large",
            f"Attachments are limited to {settings.attachment_max_bytes} bytes",
        )
    if len(data) != int(row["size_bytes"]):
        raise ProblemException(422, "size-mismatch", "Uploaded size does not match")
    await asyncio.to_thread(
        storage.put_object,
        str(row["s3_key"]),
        data,
        declared_type,
    )
    return Response(status_code=204)


@router.get("/{attachment_id}/content")
async def get_attachment_content(
    tenant_id: uuid.UUID,
    attachment_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    """Authenticated inline proxy for editor images (no presigned URL in content)."""
    engine = get_engine(request)
    storage = _storage(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    select(attachments).where(
                        attachments.c.id == attachment_id,
                        attachments.c.tenant_id == tenant_id,
                        attachments.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
    if (
        row is None
        or row["status"] != "ready"
        or row["content_type"] not in INLINE_DISPLAY_MIME_TYPES
    ):
        raise ProblemException(404, "attachment-not-found", "Attachment not found")
    data, _stored_type = await asyncio.to_thread(storage.get_object, row["s3_key"])
    safe_name = str(row["filename"]).replace('"', "")
    return Response(
        content=data,
        media_type=row["content_type"],
        headers={
            "Content-Disposition": f'inline; filename="{safe_name}"',
            "Cache-Control": "private, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/{attachment_id}/download")
async def download_attachment(
    tenant_id: uuid.UUID,
    attachment_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    """Authenticated download proxy for file cards; always attachment disposition.

    Active types (SVG, HTML) are forced to application/octet-stream with a
    sandbox CSP so a browser never renders them in the app origin (ADR 0050).
    """
    engine = get_engine(request)
    storage = _storage(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    select(attachments).where(
                        attachments.c.id == attachment_id,
                        attachments.c.tenant_id == tenant_id,
                        attachments.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
    if row is None or row["status"] != "ready":
        raise ProblemException(404, "attachment-not-found", "Attachment not found")
    data, _stored_type = await asyncio.to_thread(storage.get_object, row["s3_key"])
    safe_name = str(row["filename"]).replace('"', "")
    content_type = str(row["content_type"])
    active = content_type in ACTIVE_CONTENT_MIME_TYPES
    headers = {
        "Content-Disposition": f'attachment; filename="{safe_name}"',
        "Cache-Control": "private, max-age=300",
        "X-Content-Type-Options": "nosniff",
    }
    if active:
        headers["Content-Security-Policy"] = "sandbox"
    return Response(
        content=data,
        media_type="application/octet-stream" if active else content_type,
        headers=headers,
    )


@router.delete("/{attachment_id}", status_code=204)
async def delete_attachment(
    tenant_id: uuid.UUID,
    attachment_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    storage = getattr(request.app.state, "s3_storage", None)
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            await conn.execute(
                update(attachments)
                .where(
                    attachments.c.id == attachment_id,
                    attachments.c.tenant_id == tenant_id,
                    attachments.c.deleted_at.is_(None),
                )
                .values(
                    status="deleted",
                    deleted_at=func.now(),
                    updated_at=func.now(),
                )
                .returning(attachments.c.s3_key, attachments.c.preview_key)
            )
        ).first()
    if row is None:
        raise ProblemException(404, "attachment-not-found", "Attachment not found")
    if storage is not None:
        storage.delete_object(row[0])
        if row[1]:
            storage.delete_object(row[1])
    return Response(status_code=204)


def allowed_types() -> list[str]:
    return sorted(ALLOWED_MIME_TYPES)
