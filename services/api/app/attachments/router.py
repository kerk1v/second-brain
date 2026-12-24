from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from datetime import datetime
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import delete, func, insert, select, update

from app.accounts.audit import record_audit
from app.attachments.extract import is_summarizable_content_type
from app.attachments.policy import (
    ACTIVE_CONTENT_MIME_TYPES,
    ALLOWED_MIME_TYPES,
    IMAGE_MIME_TYPES,
    INLINE_DISPLAY_MIME_TYPES,
    attachment_s3_key,
    fold_ascii,
    is_scannable_content_type,
    preview_s3_key,
    resolve_content_type,
    sanitize_display_filename,
    sanitize_filename,
)
from app.attachments.preview import make_preview
from app.attachments.storage import StorageLike
from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.documents.service import enqueue_outbox
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import attachments, documents
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/attachments", tags=["attachments"])
logger = logging.getLogger("second_brain.attachments")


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
    has_preview: bool = False


def _content_disposition(disposition: str, filename: str) -> str:
    """Build a Content-Disposition header that carries non-ASCII names.

    HTTP headers are latin-1; use an ASCII fallback ``filename`` plus the
    RFC 5987/6266 ``filename*`` parameter so browsers show the original
    accented or non-latin filename.
    """
    utf8_name = quote(filename, safe="")
    ascii_name = fold_ascii(filename)
    ascii_name = "".join(
        ch for ch in ascii_name if ch.isprintable() and ch not in '"\\'
    )
    ascii_name = " ".join(ascii_name.split())
    if not ascii_name.strip(" .") or ascii_name.startswith("."):
        ascii_name = sanitize_filename(filename)
    return (
        f'{disposition}; filename="{ascii_name}"; '
        f"filename*=UTF-8''{utf8_name}"
    )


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
    """Serialize an attachment row. No object-storage URLs are ever returned:
    the browser fetches bytes through the API proxy endpoints only (ADR 0058)."""
    data = dict(row)
    data["has_preview"] = bool(row.get("preview_key"))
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


@router.post("", response_model=AttachmentOut, status_code=201)
async def upload_attachment(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    filename: Annotated[str, Query(min_length=1, max_length=300)],
    document_id: Annotated[uuid.UUID | None, Query()] = None,
) -> AttachmentOut:
    """Create an attachment and store its bytes through the API (ADR 0058).

    The browser sends the raw file body with its own Content-Type; the API
    validates type, size, document ownership and quota, writes the object to
    the bucket with the server-side storage client and marks the row ready.
    """
    engine = get_engine(request)
    settings = request.app.state.settings
    storage = _storage(request)
    await authorize_workspace(engine, principal, tenant_id, "member")

    content_type = resolve_content_type(
        request.headers.get("content-type", ""), filename
    )
    if content_type is None:
        raise ProblemException(
            415,
            "unsupported-media-type",
            "This file type is not allowed",
        )
    data = await request.body()
    if len(data) == 0:
        raise ProblemException(422, "empty-file", "The uploaded file is empty")
    if len(data) > settings.attachment_max_bytes:
        raise ProblemException(
            413,
            "attachment-too-large",
            f"Attachments are limited to {settings.attachment_max_bytes} bytes",
        )

    attachment_id = new_uuid7()
    display_name = sanitize_display_filename(filename)
    key = attachment_s3_key(str(tenant_id), str(attachment_id), display_name)
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        if document_id is not None:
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
        quota = await _quota_bytes(conn, tenant_id, settings.tenant_storage_quota_bytes)
        used = await _used_bytes(conn, tenant_id)
        if used + len(data) > quota:
            raise ProblemException(
                409,
                "storage-quota-exceeded",
                "Your workspaces have reached the storage quota",
            )
        await conn.execute(
            insert(attachments).values(
                id=attachment_id,
                tenant_id=tenant_id,
                document_id=document_id,
                s3_key=key,
                filename=display_name,
                content_type=content_type,
                size_bytes=len(data),
                status="pending",
                created_by=principal.user_id,
            )
        )

    try:
        await asyncio.to_thread(storage.put_object, key, data, content_type)
    except Exception:
        async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
            await conn.execute(
                update(attachments)
                .where(
                    attachments.c.id == attachment_id,
                    attachments.c.tenant_id == tenant_id,
                )
                .values(status="failed", updated_at=func.now())
            )
        raise

    async def discard_infected_upload(signature: str | None) -> None:
        await asyncio.to_thread(storage.delete_object, key)
        async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
            await conn.execute(
                delete(attachments).where(
                    attachments.c.id == attachment_id,
                    attachments.c.tenant_id == tenant_id,
                )
            )
            await record_audit(
                conn,
                tenant_id=tenant_id,
                actor_user_id=principal.user_id,
                action="attachment.malware_detected",
                target_type="attachment",
                target_id=str(attachment_id),
                metadata={
                    "filename": display_name,
                    "content_type": content_type,
                    "size_bytes": len(data),
                    "signature": signature,
                },
            )

    needs_scan = is_scannable_content_type(content_type)
    scanner = getattr(request.app.state, "malware_scanner", None)
    if needs_scan:
        if scanner is None:
            if settings.app_env == "production":
                await asyncio.to_thread(storage.delete_object, key)
                async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
                    await conn.execute(
                        delete(attachments).where(
                            attachments.c.id == attachment_id,
                            attachments.c.tenant_id == tenant_id,
                        )
                    )
                raise ProblemException(
                    503,
                    "scanning-unavailable",
                    "Virus scanning is unavailable. The file was not saved; try again later.",
                )
            logger.warning(
                "malware scanner not configured; skipping scan for attachment %s",
                attachment_id,
            )
        else:
            async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
                await conn.execute(
                    update(attachments)
                    .where(
                        attachments.c.id == attachment_id,
                        attachments.c.tenant_id == tenant_id,
                        attachments.c.status == "pending",
                    )
                    .values(status="scanning", updated_at=func.now())
                )
            try:
                scan_result = await asyncio.to_thread(scanner.scan, data)
            except Exception:
                logger.warning(
                    "malware scan failed for attachment %s",
                    attachment_id,
                    exc_info=True,
                )
                await asyncio.to_thread(storage.delete_object, key)
                async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
                    await conn.execute(
                        delete(attachments).where(
                            attachments.c.id == attachment_id,
                            attachments.c.tenant_id == tenant_id,
                        )
                    )
                raise ProblemException(
                    503,
                    "scanning-unavailable",
                    "Virus scanning is unavailable. The file was not saved; try again later.",
                ) from None
            if not scan_result.clean:
                logger.warning(
                    "malware detected in uploaded attachment %s signature=%s",
                    attachment_id,
                    scan_result.signature,
                )
                await discard_infected_upload(scan_result.signature)
                raise ProblemException(
                    422,
                    "malware-detected",
                    "This file contains malware and was deleted.",
                )

    preview_key: str | None = None
    if content_type in IMAGE_MIME_TYPES:
        candidate_key = preview_s3_key(str(tenant_id), str(attachment_id))
        try:
            preview_data = await asyncio.to_thread(make_preview, data)
            await asyncio.to_thread(
                storage.put_object, candidate_key, preview_data, "image/png"
            )
        except Exception:
            logger.warning(
                "failed to generate upload thumbnail for attachment %s",
                attachment_id,
                exc_info=True,
            )
        else:
            preview_key = candidate_key

    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        updated = (
            (
                await conn.execute(
                    update(attachments)
                    .where(
                        attachments.c.id == attachment_id,
                        attachments.c.tenant_id == tenant_id,
                        attachments.c.status.in_(("pending", "scanning")),
                    )
                    .values(
                        status="ready",
                        sha256=hashlib.sha256(data).hexdigest(),
                        preview_key=preview_key,
                        updated_at=func.now(),
                    )
                    .returning(attachments)
                )
            )
            .mappings()
            .first()
        )
        if updated is None:
            raise ProblemException(409, "attachment-state", "Attachment cannot be uploaded")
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


@router.get("/{attachment_id}/preview")
async def get_attachment_preview(
    tenant_id: uuid.UUID,
    attachment_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    """Authenticated proxy for generated raster previews (ADR 0058)."""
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
    if row is None or row["status"] != "ready" or not row.get("preview_key"):
        raise ProblemException(404, "attachment-not-found", "Attachment not found")
    data, _stored_type = await asyncio.to_thread(storage.get_object, row["preview_key"])
    return Response(
        content=data,
        media_type="image/png",
        headers={
            "Content-Disposition": 'inline; filename="preview.png"',
            "Cache-Control": "private, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )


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
    return Response(
        content=data,
        media_type=row["content_type"],
        headers={
            "Content-Disposition": _content_disposition(
                "inline", str(row["filename"])
            ),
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
    content_type = str(row["content_type"])
    active = content_type in ACTIVE_CONTENT_MIME_TYPES
    headers = {
        "Content-Disposition": _content_disposition(
            "attachment", str(row["filename"])
        ),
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
