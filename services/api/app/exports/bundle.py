"""Workspace/user ZIP export helpers (ADR 0062).

Archive layout produced by this module:

    manifest.json
    <Workspace>/
      manifest.json
      Notes/<note>.json
      Attachments/<original file>

The JSON note files contain the normalized ProseMirror content plus note
metadata; the workspace manifest maps original document and attachment ids to
archive files so an import can rewrite inline references.
"""

from __future__ import annotations

import asyncio
import io
import json
import re
import uuid
import zipfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from app.accounts.audit import record_audit
from app.attachments.policy import sanitize_display_filename
from app.documents.content import normalize_content
from app.documents.service import get_tags_for_documents
from app.errors import ProblemException
from app.models import attachments, documents, memberships, spaces, tenants
from app.tenancy import tenant_transaction, user_transaction

EXPORT_FORMAT = "secondbrain-export"
EXPORT_VERSION = 1

_UNSAFE_PATH_RE = re.compile(r'[<>:"|?*\x00-\x1f]')


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _safe_path_name(value: str, fallback: str = "file") -> str:
    if not isinstance(value, str) or not value.strip():
        return fallback
    cleaned = sanitize_display_filename(value)
    cleaned = _UNSAFE_PATH_RE.sub("_", cleaned).strip(" .")
    return (cleaned or fallback)[:120]


def _unique_name(filename: str, used: set[str]) -> str:
    if filename.lower() not in used:
        used.add(filename.lower())
        return filename
    path = Path(filename)
    stem, suffix = path.stem, path.suffix
    index = 2
    while True:
        candidate = f"{stem}-{index}{suffix}"
        if candidate.lower() not in used:
            used.add(candidate.lower())
            return candidate
        index += 1


async def gather_workspace_export(
    engine: AsyncEngine,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    workspace_scope: bool,
    storage: Any,
) -> dict[str, Any]:
    """Collect one workspace's export payload, including attachment bytes.

    ``workspace_scope`` includes all documents/attachments/spaces; otherwise
    only the exporter's own documents and attachments are included (ADR 0018).
    """
    async with tenant_transaction(engine, tenant_id, user_id) as conn:
        workspace = (
            (
                await conn.execute(
                    select(tenants.c.id, tenants.c.name, tenants.c.slug).where(
                        tenants.c.id == tenant_id,
                        tenants.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
        if workspace is None:
            raise ProblemException(404, "workspace-not-found", "Workspace not found")
        doc_stmt = select(documents).where(
            documents.c.tenant_id == tenant_id,
            documents.c.deleted_at.is_(None),
        )
        att_stmt = select(attachments).where(
            attachments.c.tenant_id == tenant_id,
            attachments.c.deleted_at.is_(None),
            attachments.c.status == "ready",
        )
        if not workspace_scope:
            doc_stmt = doc_stmt.where(documents.c.created_by == user_id)
            att_stmt = att_stmt.where(attachments.c.created_by == user_id)
        doc_rows = (
            (await conn.execute(doc_stmt.order_by(documents.c.created_at, documents.c.id)))
            .mappings()
            .all()
        )
        att_rows = (
            (await conn.execute(att_stmt.order_by(attachments.c.created_at, attachments.c.id)))
            .mappings()
            .all()
        )
        tag_map = await get_tags_for_documents(conn, tenant_id, [row["id"] for row in doc_rows])
        space_stmt = select(spaces).where(
            spaces.c.tenant_id == tenant_id,
            spaces.c.deleted_at.is_(None),
        )
        if not workspace_scope:
            used_space_ids = {row["space_id"] for row in doc_rows if row["space_id"]}
            if not used_space_ids:
                space_rows: list[Any] = []
            else:
                space_rows = (
                    (
                        await conn.execute(
                            space_stmt.where(spaces.c.id.in_(used_space_ids)).order_by(
                                spaces.c.position, spaces.c.created_at, spaces.c.id
                            )
                        )
                    )
                    .mappings()
                    .all()
                )
        else:
            space_rows = (
                (
                    await conn.execute(
                        space_stmt.order_by(spaces.c.position, spaces.c.created_at, spaces.c.id)
                    )
                )
                .mappings()
                .all()
            )
        await record_audit(
            conn,
            tenant_id=tenant_id,
            actor_user_id=user_id,
            action="workspace.exported",
            target_type="tenant",
            target_id=str(tenant_id),
            metadata={
                "scope": "workspace" if workspace_scope else "own",
                "documents": len(doc_rows),
                "attachments": len(att_rows),
                "format": "zip",
            },
        )

    attachment_payloads: list[dict[str, Any]] = []
    if att_rows and storage is None:
        raise ProblemException(
            503,
            "storage-not-configured",
            "Attachment storage is not configured",
        )
    for row in att_rows:
        data, _stored_type = await asyncio.to_thread(storage.get_object, row["s3_key"])
        attachment_payloads.append(
            {
                "id": str(row["id"]),
                "document_id": str(row["document_id"]) if row["document_id"] else None,
                "filename": row["filename"],
                "content_type": row["content_type"],
                "size_bytes": row["size_bytes"],
                "sha256": row.get("sha256"),
                "data": data,
            }
        )

    return {
        "workspace": {
            "id": str(workspace["id"]),
            "name": workspace["name"],
            "slug": workspace["slug"],
        },
        "spaces": [
            {
                "id": str(row["id"]),
                "name": row["name"],
                "icon": row["icon"],
                "position": row["position"],
                "kind": row["kind"],
                "outcome": row["outcome"],
                "status": row["status"],
                "due_date": _iso(row["due_date"]),
                "archived_at": _iso(row["archived_at"]),
                "created_at": _iso(row["created_at"]),
            }
            for row in space_rows
        ],
        "notes": [
            {
                "id": str(row["id"]),
                "title": row["title"],
                "content": normalize_content(row["content"]),
                "space_id": str(row["space_id"]) if row["space_id"] else None,
                "inbox": bool(row["inbox"]),
                "tags": [
                    {"name": tag["name"], "color": tag.get("color")}
                    for tag in tag_map.get(row["id"], [])
                ],
                "summary": row["summary"],
                "source_url": row["source_url"],
                "archived_at": _iso(row["archived_at"]),
                "created_at": _iso(row["created_at"]),
                "updated_at": _iso(row["updated_at"]),
            }
            for row in doc_rows
        ],
        "attachments": attachment_payloads,
    }


def build_export_zip(payloads: list[dict[str, Any]]) -> bytes:
    buffer = io.BytesIO()
    exported_at = datetime.now(UTC).isoformat()
    root_workspaces: list[dict[str, Any]] = []
    used_folders: set[str] = set()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for payload in payloads:
            workspace = payload["workspace"]
            folder = _unique_name(
                _safe_path_name(workspace.get("name") or "", "Workspace"),
                used_folders,
            )
            used_note_names: set[str] = set()
            used_attachment_names: set[str] = set()
            note_index: list[dict[str, Any]] = []
            attachment_index: list[dict[str, Any]] = []
            for note in payload["notes"]:
                base = _safe_path_name(note.get("title") or "", "Untitled")
                filename = _unique_name(f"{base}.json", used_note_names)
                relative = f"Notes/{filename}"
                archive.writestr(
                    f"{folder}/{relative}",
                    json.dumps(note, ensure_ascii=False, indent=2),
                )
                note_index.append(
                    {
                        "id": note["id"],
                        "title": note["title"],
                        "file": relative,
                    }
                )
            for attachment in payload["attachments"]:
                filename = _unique_name(
                    _safe_path_name(attachment.get("filename") or "", "file"),
                    used_attachment_names,
                )
                relative = f"Attachments/{filename}"
                archive.writestr(f"{folder}/{relative}", attachment["data"])
                attachment_index.append(
                    {
                        "id": attachment["id"],
                        "document_id": attachment.get("document_id"),
                        "file": relative,
                        "filename": attachment["filename"],
                        "content_type": attachment["content_type"],
                        "size_bytes": attachment["size_bytes"],
                        "sha256": attachment.get("sha256"),
                    }
                )
            workspace_manifest = {
                "format": EXPORT_FORMAT,
                "version": EXPORT_VERSION,
                "workspace": workspace,
                "spaces": payload["spaces"],
                "notes": note_index,
                "attachments": attachment_index,
            }
            archive.writestr(
                f"{folder}/manifest.json",
                json.dumps(workspace_manifest, ensure_ascii=False, indent=2),
            )
            root_workspaces.append(
                {
                    "name": workspace.get("name"),
                    "slug": workspace.get("slug"),
                    "path": f"{folder}/",
                }
            )
        archive.writestr(
            "manifest.json",
            json.dumps(
                {
                    "format": EXPORT_FORMAT,
                    "version": EXPORT_VERSION,
                    "exported_at": exported_at,
                    "workspaces": root_workspaces,
                },
                ensure_ascii=False,
                indent=2,
            ),
        )
    return buffer.getvalue()


async def list_exportable_workspaces(
    engine: AsyncEngine, user_id: uuid.UUID
) -> list[dict[str, Any]]:
    async with user_transaction(engine, user_id) as conn:
        rows = (
            (
                await conn.execute(
                    select(
                        tenants.c.id,
                        tenants.c.name,
                        tenants.c.slug,
                        memberships.c.role,
                    )
                    .select_from(memberships.join(tenants, memberships.c.tenant_id == tenants.c.id))
                    .where(
                        memberships.c.user_id == user_id,
                        memberships.c.status == "active",
                        tenants.c.deleted_at.is_(None),
                    )
                    .order_by(tenants.c.created_at, tenants.c.id)
                )
            )
            .mappings()
            .all()
        )
    return [dict(row) for row in rows]
