from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.dependencies import (
    authorize_workspace,
    get_engine,
    get_principal,
    get_settings,
)
from app.auth.principal import Principal
from app.documents.content import normalize_content
from app.documents.service import get_tags_for_documents
from app.errors import ProblemException
from app.exports.bundle import (
    build_export_zip,
    gather_workspace_export,
    list_exportable_workspaces,
)
from app.exports.importer import import_archive
from app.models import (
    ai_messages,
    ai_pending_actions,
    ai_threads,
    ai_usage,
    attachments,
    documents,
)
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}", tags=["exports"])
me_router = APIRouter(prefix="/v1", tags=["exports"])


class ZipImportResult(BaseModel):
    workspace_id: str
    workspace_name: str
    created_workspace: bool
    notes_imported: int
    attachments_imported: int
    spaces_created: int


@router.get("/export.zip")
async def export_workspace_zip(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    role = await authorize_workspace(engine, principal, tenant_id, "member")
    storage = getattr(request.app.state, "s3_storage", None)
    payload = await gather_workspace_export(
        engine,
        tenant_id,
        principal.user_id,
        workspace_scope=role in ("owner", "admin"),
        storage=storage,
    )
    data = build_export_zip([payload])
    return Response(
        content=data,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="secondbrain-workspace-export.zip"',
            "Cache-Control": "no-store",
        },
    )


@me_router.get("/me/export.zip")
async def export_user_data_zip(
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    storage = getattr(request.app.state, "s3_storage", None)
    workspaces = await list_exportable_workspaces(engine, principal.user_id)
    payloads = []
    for workspace in workspaces:
        if workspace["role"] == "viewer":
            continue
        payloads.append(
            await gather_workspace_export(
                engine,
                workspace["id"],
                principal.user_id,
                workspace_scope=workspace["role"] in ("owner", "admin"),
                storage=storage,
            )
        )
    data = build_export_zip(payloads)
    return Response(
        content=data,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="secondbrain-export.zip"',
            "Cache-Control": "no-store",
        },
    )


@me_router.post("/import/zip", response_model=ZipImportResult)
async def import_zip(
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    workspace_id: Annotated[uuid.UUID | None, Query()] = None,
    name: Annotated[str | None, Query(max_length=80)] = None,
) -> ZipImportResult:
    settings = get_settings(request)
    engine = get_engine(request)
    if workspace_id is not None:
        await authorize_workspace(engine, principal, workspace_id, "member")
    data = await request.body()
    if len(data) == 0:
        raise ProblemException(422, "empty-file", "The uploaded file is empty")
    if len(data) > settings.import_max_bytes:
        raise ProblemException(
            413,
            "import-too-large",
            f"Imports are limited to {settings.import_max_bytes} bytes",
        )
    storage = getattr(request.app.state, "s3_storage", None)
    result = await import_archive(
        engine,
        storage,
        principal,
        data,
        settings,
        workspace_id=workspace_id,
        name=name,
        malware_scanner=getattr(request.app.state, "malware_scanner", None),
    )
    return ZipImportResult.model_validate(result)


@router.get("/export")
async def export_workspace(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> dict[str, Any]:
    engine = get_engine(request)
    role = await authorize_workspace(engine, principal, tenant_id, "member")
    workspace_scope = role in ("owner", "admin")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        doc_stmt = select(documents).where(
            documents.c.tenant_id == tenant_id,
            documents.c.deleted_at.is_(None),
        )
        att_stmt = select(attachments).where(
            attachments.c.tenant_id == tenant_id,
            attachments.c.deleted_at.is_(None),
        )
        if not workspace_scope:
            doc_stmt = doc_stmt.where(documents.c.created_by == principal.user_id)
            att_stmt = att_stmt.where(attachments.c.created_by == principal.user_id)
        doc_rows = (await conn.execute(doc_stmt.order_by(documents.c.created_at))).mappings().all()
        att_rows = (
            (await conn.execute(att_stmt.order_by(attachments.c.created_at))).mappings().all()
        )
        tag_map = await get_tags_for_documents(conn, tenant_id, [row["id"] for row in doc_rows])
        thread_stmt = select(ai_threads).where(
            ai_threads.c.tenant_id == tenant_id,
            ai_threads.c.deleted_at.is_(None),
        )
        if not workspace_scope:
            thread_stmt = thread_stmt.where(ai_threads.c.user_id == principal.user_id)
        thread_rows = (
            (await conn.execute(thread_stmt.order_by(ai_threads.c.created_at))).mappings().all()
        )
        thread_ids = [row["id"] for row in thread_rows]
        message_rows: list = []
        action_rows: list = []
        if thread_ids:
            message_rows = (
                (
                    await conn.execute(
                        select(ai_messages)
                        .where(
                            ai_messages.c.tenant_id == tenant_id,
                            ai_messages.c.thread_id.in_(thread_ids),
                        )
                        .order_by(ai_messages.c.created_at)
                    )
                )
                .mappings()
                .all()
            )
            action_rows = (
                (
                    await conn.execute(
                        select(ai_pending_actions)
                        .where(
                            ai_pending_actions.c.tenant_id == tenant_id,
                            ai_pending_actions.c.thread_id.in_(thread_ids),
                        )
                        .order_by(ai_pending_actions.c.created_at)
                    )
                )
                .mappings()
                .all()
            )
        usage_stmt = select(ai_usage).where(ai_usage.c.tenant_id == tenant_id)
        if not workspace_scope:
            usage_stmt = usage_stmt.where(ai_usage.c.user_id == principal.user_id)
        usage_rows = (
            (await conn.execute(usage_stmt.order_by(ai_usage.c.created_at))).mappings().all()
        )
    messages_by_thread: dict = {}
    for row in message_rows:
        messages_by_thread.setdefault(row["thread_id"], []).append(
            {
                "id": str(row["id"]),
                "role": row["role"],
                "mode": row["mode"],
                "content": row["content"],
                "citations": row.get("citations") or [],
                "provider": row.get("provider"),
                "model": row.get("model"),
                "reasoning_effort": row.get("reasoning_effort"),
                "created_at": row["created_at"].isoformat(),
            }
        )
    actions_by_thread: dict = {}
    for row in action_rows:
        actions_by_thread.setdefault(row["thread_id"], []).append(
            {
                "id": str(row["id"]),
                "action_type": row["action_type"],
                "target_document_id": (
                    str(row["target_document_id"]) if row.get("target_document_id") else None
                ),
                "payload": row.get("payload") or {},
                "preview": row.get("preview") or {},
                "status": row["status"],
                "result_document_id": (
                    str(row["result_document_id"]) if row.get("result_document_id") else None
                ),
                "created_at": row["created_at"].isoformat(),
                "resolved_at": (
                    row["resolved_at"].isoformat() if row.get("resolved_at") else None
                ),
            }
        )
    return {
        "scope": "workspace" if workspace_scope else "own",
        "exported_at": datetime.now(UTC).isoformat(),
        "documents": [
            {
                "id": str(row["id"]),
                "title": row["title"],
                "content": normalize_content(row["content"]),
                "plaintext": row["plaintext"],
                "version": row["version"],
                "space_id": str(row["space_id"]) if row["space_id"] else None,
                "inbox": row["inbox"],
                "tags": [
                    {"id": str(tag["id"]), "name": tag["name"], "color": tag["color"]}
                    for tag in tag_map.get(row["id"], [])
                ],
                "created_by": str(row["created_by"]),
                "updated_by": str(row["updated_by"]),
                "created_at": row["created_at"].isoformat(),
                "updated_at": row["updated_at"].isoformat(),
            }
            for row in doc_rows
        ],
        "attachments": [
            {
                "id": str(row["id"]),
                "document_id": str(row["document_id"]) if row["document_id"] else None,
                "filename": row["filename"],
                "content_type": row["content_type"],
                "size_bytes": row["size_bytes"],
                "status": row["status"],
                "created_by": str(row["created_by"]),
                "created_at": row["created_at"].isoformat(),
            }
            for row in att_rows
        ],
        "ai_threads": [
            {
                "id": str(row["id"]),
                "user_id": str(row["user_id"]),
                "title": row["title"],
                "created_at": row["created_at"].isoformat(),
                "updated_at": row["updated_at"].isoformat(),
                "messages": messages_by_thread.get(row["id"], []),
                "pending_actions": actions_by_thread.get(row["id"], []),
            }
            for row in thread_rows
        ],
        "ai_usage": [
            {
                "id": str(row["id"]),
                "user_id": str(row["user_id"]) if row.get("user_id") else None,
                "feature": row["feature"],
                "provider": row["provider"],
                "model": row["model"],
                "reasoning_effort": row.get("reasoning_effort"),
                "credential_scope": row.get("credential_scope"),
                "input_tokens": row["input_tokens"],
                "output_tokens": row["output_tokens"],
                "cached_input_tokens": row["cached_input_tokens"],
                "reasoning_tokens": row["reasoning_tokens"],
                "total_tokens": row["total_tokens"],
                "request_units": row["request_units"],
                "usage_is_estimated": row["usage_is_estimated"],
                "price_version": row["price_version"],
                "currency": row["currency"],
                "estimated_cost": float(row["estimated_cost"] or 0),
                "latency_ms": row.get("latency_ms"),
                "status": row["status"],
                "created_at": row["created_at"].isoformat(),
            }
            for row in usage_rows
        ],
    }
