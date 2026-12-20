from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.documents.content import normalize_content
from app.documents.service import get_tags_for_documents
from app.models import attachments, documents
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}", tags=["exports"])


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
    }
