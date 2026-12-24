"""ZIP export parsing and import into an existing or new workspace (ADR 0062)."""

from __future__ import annotations

import asyncio
import copy
import hashlib
import io
import json
import logging
import uuid
import zipfile
from datetime import UTC, date, datetime
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, insert, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.accounts.audit import record_audit
from app.attachments.policy import (
    IMAGE_MIME_TYPES,
    attachment_s3_key,
    is_scannable_content_type,
    preview_s3_key,
    resolve_content_type,
    sanitize_display_filename,
)
from app.attachments.preview import make_preview
from app.auth.principal import Principal
from app.auth.seed import unique_tenant_slug
from app.billing.plans import owned_usage_for_tenant, tenant_entitlements
from app.documents.content import content_hash, normalize_content
from app.documents.plaintext import extract_plaintext
from app.documents.service import enqueue_outbox, snapshot_version, sync_wiki_links
from app.errors import ProblemException
from app.exports.bundle import EXPORT_FORMAT, EXPORT_VERSION
from app.ids import new_uuid7
from app.models import attachments, document_tags, documents, memberships, spaces, tags, tenants
from app.tenancy import tenant_transaction, user_transaction

logger = logging.getLogger("second_brain.exports")

MAX_IMPORT_ENTRIES = 20_000


def _invalid(message: str = "The uploaded file is not a valid export archive") -> ProblemException:
    return ProblemException(422, "invalid-export", message)


def _safe_relative(value: Any) -> str:
    if not isinstance(value, str):
        raise _invalid("Archive paths must be strings")
    rel = value.replace("\\", "/")
    if not rel or rel.startswith("/") or "\x00" in rel:
        raise _invalid("Unsafe path in export archive")
    parts = rel.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise _invalid("Unsafe path in export archive")
    return "/".join(parts)


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if not isinstance(value, str) or not value.strip():
        return None
    cleaned = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _parse_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _clean_source_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    parsed = urlsplit(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return cleaned[:2000]


def _clean_workspace_name(value: str | None) -> str:
    name = " ".join((value or "").split()).strip()
    return name[:80]


def _parse_note(note: Any, ref: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(note, dict):
        raise _invalid("Note files must contain JSON objects")
    note_id = str(note.get("id") or ref.get("id") or "").strip()
    if not note_id:
        raise _invalid("A note is missing its id")
    title = note.get("title")
    if not isinstance(title, str):
        title = str(ref.get("title") or "")
    tags: list[dict[str, Any]] = []
    raw_tags = note.get("tags")
    if isinstance(raw_tags, list):
        for tag in raw_tags:
            if isinstance(tag, dict):
                name = str(tag.get("name") or "").strip()[:60]
                color = tag.get("color") if isinstance(tag.get("color"), str) else None
            elif isinstance(tag, str):
                name = tag.strip()[:60]
                color = None
            else:
                continue
            if name:
                tags.append({"name": name, "color": color})
    summary = note.get("summary")
    summary_value = (
        summary.strip()[:20_000] if isinstance(summary, str) and summary.strip() else None
    )
    space_id = note.get("space_id")
    return {
        "id": note_id,
        "title": title[:500],
        "content": normalize_content(note.get("content")),
        "space_id": str(space_id) if isinstance(space_id, str) and space_id else None,
        "inbox": bool(note.get("inbox", True)),
        "tags": tags,
        "summary": summary_value,
        "source_url": _clean_source_url(note.get("source_url")),
        "archived_at": _parse_datetime(note.get("archived_at")),
        "created_at": _parse_datetime(note.get("created_at")),
        "updated_at": _parse_datetime(note.get("updated_at")),
    }


def parse_export_archive(data: bytes, settings: Any) -> list[dict[str, Any]]:
    """Parse and validate an export ZIP without touching the database."""
    if len(data) == 0:
        raise ProblemException(422, "empty-file", "The uploaded file is empty")
    if len(data) > settings.import_max_bytes:
        raise ProblemException(
            413,
            "import-too-large",
            f"Imports are limited to {settings.import_max_bytes} bytes",
        )
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, OSError) as exc:
        raise _invalid() from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_IMPORT_ENTRIES:
            raise ProblemException(413, "import-too-large", "The export archive has too many files")
        files: dict[str, zipfile.ZipInfo] = {}
        total_uncompressed = 0
        for info in infos:
            if info.is_dir():
                continue
            name = _safe_relative(info.filename)
            if name in files:
                raise _invalid("The export archive contains duplicate file names")
            total_uncompressed += max(0, int(info.file_size))
            if total_uncompressed > settings.import_max_uncompressed_bytes:
                raise ProblemException(
                    413,
                    "import-too-large",
                    "The export archive expands to more data than allowed",
                )
            files[name] = info

        def read_json(name: str) -> Any:
            try:
                raw = archive.read(files[name])
                return json.loads(raw.decode("utf-8"))
            except (KeyError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise _invalid("An export file is not valid JSON") from exc

        root_manifest = read_json("manifest.json") if "manifest.json" in files else None
        entries: list[tuple[str, dict[str, Any] | None]] = []
        if root_manifest is not None:
            if not isinstance(root_manifest, dict) or root_manifest.get("format") != EXPORT_FORMAT:
                raise _invalid("The archive is not a Second Brain export")
            if int(root_manifest.get("version") or 0) > EXPORT_VERSION:
                raise _invalid("This export archive uses a newer format version")
            workspace_list = root_manifest.get("workspaces")
            if not isinstance(workspace_list, list) or not workspace_list:
                raise _invalid("The export archive lists no workspaces")
            for item in workspace_list:
                if not isinstance(item, dict):
                    raise _invalid("Invalid workspace entry in export manifest")
                path = _safe_relative(str(item.get("path") or "").strip("/"))
                entries.append((path, item))
        else:
            for name in sorted(files):
                if name == "manifest.json" or not name.endswith("/manifest.json"):
                    continue
                prefix = name[: -len("/manifest.json")]
                manifest = read_json(name)
                if not isinstance(manifest, dict):
                    raise _invalid("Workspace manifests must be JSON objects")
                if manifest.get("format") not in (None, EXPORT_FORMAT):
                    raise _invalid("Unknown workspace manifest format")
                entries.append((prefix, None))
            if not entries:
                prefixes = sorted(
                    {
                        name.split("/")[0]
                        for name in files
                        if len(name.split("/")) >= 3
                        and name.split("/")[1] in ("Notes", "Attachments")
                    }
                )
                entries = [(prefix, None) for prefix in prefixes]
        if not entries:
            raise _invalid("The export archive has no workspaces")

        def lookup(prefix: str, relative: str) -> str:
            rel = _safe_relative(relative)
            full = f"{prefix}/{rel}"
            if full not in files:
                raise _invalid("The export archive is missing a referenced file")
            return full

        parsed: list[dict[str, Any]] = []
        for prefix, root_item in entries:
            prefix = _safe_relative(prefix)
            workspace_manifest: dict[str, Any] | None = None
            manifest_name = f"{prefix}/manifest.json"
            if manifest_name in files:
                workspace_manifest = read_json(manifest_name)
                if not isinstance(workspace_manifest, dict):
                    raise _invalid("Workspace manifests must be JSON objects")
                if workspace_manifest.get("format") not in (None, EXPORT_FORMAT):
                    raise _invalid("Unknown workspace manifest format")
            raw_spaces = (workspace_manifest or {}).get("spaces") or []
            if not isinstance(raw_spaces, list):
                raise _invalid("Workspace spaces must be a list")

            notes: list[dict[str, Any]] = []
            note_refs = (workspace_manifest or {}).get("notes")
            if isinstance(note_refs, list):
                for ref in note_refs:
                    if not isinstance(ref, dict) or not ref.get("file"):
                        raise _invalid("Invalid note entry in workspace manifest")
                    note_name = lookup(prefix, str(ref["file"]))
                    notes.append(_parse_note(read_json(note_name), ref))
            elif workspace_manifest is None:
                for name in sorted(files):
                    if name.startswith(f"{prefix}/Notes/") and name.endswith(".json"):
                        notes.append(
                            _parse_note(
                                read_json(name),
                                {"file": name[len(prefix) + 1 :]},
                            )
                        )

            attachment_payloads: list[dict[str, Any]] = []
            attachment_refs = (workspace_manifest or {}).get("attachments")
            if isinstance(attachment_refs, list):
                for ref in attachment_refs:
                    if not isinstance(ref, dict) or not ref.get("file"):
                        raise _invalid("Invalid attachment entry in workspace manifest")
                    attachment_name = lookup(prefix, str(ref["file"]))
                    filename = str(ref.get("filename") or PurePosixPath(attachment_name).name)
                    old_id = str(ref.get("id") or "").strip()
                    if not old_id:
                        raise _invalid("An attachment is missing its id")
                    document_id = ref.get("document_id")
                    attachment_payloads.append(
                        {
                            "id": old_id,
                            "document_id": str(document_id) if document_id else None,
                            "filename": filename,
                            "content_type": str(ref.get("content_type") or ""),
                            "data": archive.read(files[attachment_name]),
                        }
                    )
            elif workspace_manifest is None:
                for name in sorted(files):
                    if name.startswith(f"{prefix}/Attachments/"):
                        filename = PurePosixPath(name).name
                        attachment_payloads.append(
                            {
                                "id": f"file:{prefix}:{filename}",
                                "document_id": None,
                                "filename": filename,
                                "content_type": "",
                                "data": archive.read(files[name]),
                            }
                        )

            workspace_meta = (
                workspace_manifest.get("workspace")
                if workspace_manifest and isinstance(workspace_manifest.get("workspace"), dict)
                else {}
            )
            workspace_name = str(
                workspace_meta.get("name")
                or (root_item or {}).get("name")
                or PurePosixPath(prefix).name
                or "Imported workspace"
            )
            parsed.append(
                {
                    "name": workspace_name,
                    "slug": str(workspace_meta.get("slug") or (root_item or {}).get("slug") or ""),
                    "spaces": raw_spaces,
                    "notes": notes,
                    "attachments": attachment_payloads,
                }
            )
        return parsed


def _rewrite_references(
    node: Any, document_map: dict[str, str], attachment_map: dict[str, str]
) -> None:
    if isinstance(node, dict):
        node_type = node.get("type")
        attrs = node.get("attrs")
        if isinstance(attrs, dict):
            if node_type == "wikiLink" and "documentId" in attrs:
                old = attrs.get("documentId")
                attrs["documentId"] = document_map.get(str(old)) if old else None
            if node_type in ("image", "fileAttachment") and "attachmentId" in attrs:
                old = attrs.get("attachmentId")
                if old is not None:
                    mapped = attachment_map.get(str(old))
                    attrs["attachmentId"] = mapped
                    if node_type == "image" and mapped:
                        attrs["src"] = None
        doc = node.get("doc")
        if isinstance(doc, dict):
            _rewrite_references(doc, document_map, attachment_map)
        for child in node.get("content") or []:
            _rewrite_references(child, document_map, attachment_map)
    elif isinstance(node, list):
        for item in node:
            _rewrite_references(item, document_map, attachment_map)


def _validate_spaces(raw_spaces: list[Any]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for raw in raw_spaces:
        if not isinstance(raw, dict):
            continue
        name = " ".join(str(raw.get("name") or "").split()).strip()[:80]
        if not name:
            continue
        kind = (
            raw.get("kind")
            if raw.get("kind") in ("project", "area", "resource", "archive")
            else "resource"
        )
        status = (
            raw.get("status")
            if raw.get("status") in ("active", "paused", "completed")
            else "active"
        )
        try:
            position = max(0, min(10_000, int(raw.get("position") or 0)))
        except (TypeError, ValueError):
            position = 0
        cleaned.append(
            {
                "id": str(raw.get("id") or ""),
                "name": name,
                "icon": str(raw["icon"])[:40]
                if isinstance(raw.get("icon"), str) and raw["icon"].strip()
                else None,
                "position": position,
                "kind": kind,
                "outcome": str(raw["outcome"])[:500]
                if isinstance(raw.get("outcome"), str) and raw["outcome"].strip()
                else None,
                "status": status,
                "due_date": _parse_date(raw.get("due_date")),
                "archived_at": _parse_datetime(raw.get("archived_at")),
            }
        )
    return cleaned


async def _apply_tags(
    conn: AsyncConnection,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    tag_entries: list[dict[str, Any]],
) -> None:
    seen: set[str] = set()
    for entry in tag_entries:
        name = " ".join(str(entry.get("name") or "").split()).strip()[:60]
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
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
            color = entry.get("color") if isinstance(entry.get("color"), str) else None
            await conn.execute(
                insert(tags).values(
                    id=tag_id,
                    tenant_id=tenant_id,
                    name=name,
                    color=color[:40] if color else None,
                )
            )
        else:
            tag_id = existing
        await conn.execute(
            pg_insert(document_tags)
            .values(tenant_id=tenant_id, document_id=document_id, tag_id=tag_id)
            .on_conflict_do_nothing(index_elements=["tenant_id", "document_id", "tag_id"])
        )


async def _insert_parsed_workspaces(
    conn: AsyncConnection,
    *,
    tenant_id: uuid.UUID,
    principal: Principal,
    prepared: list[dict[str, Any]],
    storage: Any,
    uploaded_keys: list[str],
) -> dict[str, int]:
    total_notes = sum(len(workspace["notes"]) for workspace in prepared)
    total_bytes = sum(
        len(attachment["data"])
        for workspace in prepared
        for attachment in workspace["attachments_prepared"]
    )
    limits = await tenant_entitlements(conn, tenant_id)
    usage = await owned_usage_for_tenant(conn, tenant_id)
    if int(usage["documents"]) + total_notes > int(limits["max_documents"]):
        raise ProblemException(
            403,
            "plan-limit-reached",
            "Your workspaces have reached the document limit for the current plan",
            plan=limits["plan"],
        )
    if int(usage["storage_bytes"]) + total_bytes > int(limits["storage_bytes"]):
        raise ProblemException(
            409,
            "storage-quota-exceeded",
            "Your workspaces have reached the storage quota",
        )

    existing_spaces = (
        (
            await conn.execute(
                select(spaces.c.id, spaces.c.name).where(
                    spaces.c.tenant_id == tenant_id,
                    spaces.c.deleted_at.is_(None),
                )
            )
        )
        .mappings()
        .all()
    )
    spaces_by_name = {str(row["name"]).strip().lower(): row["id"] for row in existing_spaces}
    spaces_created = 0
    document_records: list[tuple[uuid.UUID, str, dict[str, Any]]] = []
    imported_notes = 0
    imported_attachments = 0

    for workspace in prepared:
        space_map: dict[str, uuid.UUID] = {}
        for space_entry in _validate_spaces(workspace["spaces"]):
            key = space_entry["name"].lower()
            target_spaces_id = spaces_by_name.get(key)
            if target_spaces_id is None:
                target_spaces_id = new_uuid7()
                await conn.execute(
                    insert(spaces).values(
                        id=target_spaces_id,
                        tenant_id=tenant_id,
                        name=space_entry["name"],
                        icon=space_entry["icon"],
                        position=space_entry["position"],
                        kind=space_entry["kind"],
                        outcome=space_entry["outcome"],
                        status=space_entry["status"],
                        due_date=space_entry["due_date"],
                        archived_at=space_entry["archived_at"],
                    )
                )
                spaces_by_name[key] = target_spaces_id
                spaces_created += 1
            if space_entry["id"]:
                space_map[space_entry["id"]] = target_spaces_id

        for note in workspace["notes"]:
            new_document_id = workspace["doc_map"][note["id"]]
            content = copy.deepcopy(note["content"])
            _rewrite_references(content, workspace["doc_map"], workspace["att_map"])
            title = note["title"]
            plaintext = extract_plaintext(content)
            digest = content_hash(title, content)
            space_id = space_map.get(note.get("space_id") or "")
            values: dict[str, Any] = {
                "id": new_document_id,
                "tenant_id": tenant_id,
                "space_id": space_id,
                "inbox": space_id is None,
                "title": title,
                "content": content,
                "plaintext": plaintext,
                "content_hash": digest,
                "summary": note.get("summary"),
                "source_url": note.get("source_url"),
                "archived_at": note.get("archived_at"),
                "version": 1,
                "created_by": principal.user_id,
                "updated_by": principal.user_id,
            }
            if note.get("created_at") is not None:
                values["created_at"] = note["created_at"]
            if note.get("updated_at") is not None:
                values["updated_at"] = note["updated_at"]
            await conn.execute(insert(documents).values(**values))
            await snapshot_version(
                conn,
                tenant_id=tenant_id,
                document_id=new_document_id,
                version=1,
                title=title,
                content=content,
                plaintext=plaintext,
                digest=digest,
                user_id=principal.user_id,
                source="import",
            )
            await _apply_tags(conn, tenant_id, new_document_id, note.get("tags") or [])
            document_records.append((new_document_id, plaintext, content))
            imported_notes += 1

    # Links are synced after all notes exist so IDs between notes resolve.
    for document_id, plaintext, content in document_records:
        await sync_wiki_links(
            conn,
            tenant_id=tenant_id,
            document_id=document_id,
            plaintext=plaintext,
            content=content,
        )
        await enqueue_outbox(
            conn,
            tenant_id=tenant_id,
            event_type="document.changed",
            aggregate_type="document",
            aggregate_id=document_id,
            payload={"document_id": str(document_id)},
        )

    for workspace in prepared:
        for attachment in workspace["attachments_prepared"]:
            old_document_id = attachment.get("document_id")
            new_document_id = workspace["doc_map"].get(old_document_id) if old_document_id else None
            key = attachment_s3_key(str(tenant_id), str(attachment["id"]), attachment["filename"])
            await asyncio.to_thread(
                storage.put_object, key, attachment["data"], attachment["content_type"]
            )
            uploaded_keys.append(key)
            preview_key: str | None = None
            if attachment["content_type"] in IMAGE_MIME_TYPES:
                try:
                    preview = await asyncio.to_thread(make_preview, attachment["data"])
                except Exception:
                    logger.warning(
                        "failed to create preview for imported attachment %s",
                        attachment["id"],
                        exc_info=True,
                    )
                    preview = None
                if preview is not None:
                    candidate = preview_s3_key(str(tenant_id), str(attachment["id"]))
                    try:
                        await asyncio.to_thread(storage.put_object, candidate, preview, "image/png")
                        uploaded_keys.append(candidate)
                        preview_key = candidate
                    except Exception:
                        logger.warning(
                            "failed to store preview for imported attachment %s",
                            attachment["id"],
                            exc_info=True,
                        )
            await conn.execute(
                insert(attachments).values(
                    id=attachment["id"],
                    tenant_id=tenant_id,
                    document_id=new_document_id,
                    s3_key=key,
                    preview_key=preview_key,
                    filename=attachment["filename"],
                    content_type=attachment["content_type"],
                    size_bytes=len(attachment["data"]),
                    sha256=hashlib.sha256(attachment["data"]).hexdigest(),
                    status="ready",
                    created_by=principal.user_id,
                )
            )
            imported_attachments += 1

    return {
        "notes": imported_notes,
        "attachments": imported_attachments,
        "spaces_created": spaces_created,
    }


async def _audit_import_malware(
    engine: AsyncEngine,
    principal: Principal,
    workspace_id: uuid.UUID | None,
    *,
    filename: str,
    content_type: str,
    signature: str | None,
) -> None:
    metadata = {
        "filename": filename,
        "content_type": content_type,
        "signature": signature,
        "source": "import",
    }
    if workspace_id is not None:
        async with tenant_transaction(engine, workspace_id, principal.user_id) as conn:
            await record_audit(
                conn,
                tenant_id=workspace_id,
                actor_user_id=principal.user_id,
                action="attachment.malware_detected",
                target_type="import",
                metadata=metadata,
            )
    else:
        async with user_transaction(engine, principal.user_id) as conn:
            await record_audit(
                conn,
                actor_user_id=principal.user_id,
                action="attachment.malware_detected",
                target_type="import",
                metadata=metadata,
            )


async def import_archive(
    engine: AsyncEngine,
    storage: Any,
    principal: Principal,
    data: bytes,
    settings: Any,
    *,
    workspace_id: uuid.UUID | None = None,
    name: str | None = None,
    malware_scanner: Any = None,
) -> dict[str, Any]:
    parsed = parse_export_archive(data, settings)
    if storage is None and any(ws["attachments"] for ws in parsed):
        raise ProblemException(
            503,
            "storage-not-configured",
            "Attachment storage is not configured",
        )

    prepared: list[dict[str, Any]] = []
    for workspace in parsed:
        document_map: dict[str, str] = {}
        attachment_map: dict[str, str] = {}
        planned_notes = []
        for index, note in enumerate(workspace["notes"]):
            key = note["id"] if note["id"] not in document_map else f"{note['id']}#{index}"
            if key != note["id"]:
                note = {**note, "id": key}
            document_map[key] = str(new_uuid7())
            planned_notes.append(note)
        prepared_attachments: list[dict[str, Any]] = []
        for attachment in workspace["attachments"]:
            filename = sanitize_display_filename(attachment["filename"])
            content_type = resolve_content_type(attachment["content_type"], filename)
            if content_type is None:
                raise ProblemException(
                    422,
                    "unsupported-media-type",
                    f"Attachment type is not allowed: {filename}",
                )
            blob = attachment["data"]
            if len(blob) > settings.attachment_max_bytes:
                raise ProblemException(
                    413,
                    "attachment-too-large",
                    f"Attachments are limited to {settings.attachment_max_bytes} bytes",
                )
            if is_scannable_content_type(content_type):
                if malware_scanner is None:
                    if settings.app_env == "production":
                        raise ProblemException(
                            503,
                            "scanning-unavailable",
                            "Virus scanning is unavailable. The import was rejected.",
                        )
                else:
                    try:
                        scan_result = await asyncio.to_thread(malware_scanner.scan, blob)
                    except Exception:
                        raise ProblemException(
                            503,
                            "scanning-unavailable",
                            "Virus scanning is unavailable. The import was rejected.",
                        ) from None
                    if not scan_result.clean:
                        await _audit_import_malware(
                            engine,
                            principal,
                            workspace_id,
                            filename=filename,
                            content_type=content_type,
                            signature=scan_result.signature,
                        )
                        raise ProblemException(
                            422,
                            "malware-detected",
                            "The import contains a file with malware and was rejected.",
                        )
            new_attachment_id = new_uuid7()
            attachment_map[attachment["id"]] = str(new_attachment_id)
            prepared_attachments.append(
                {
                    "id": new_attachment_id,
                    "document_id": attachment.get("document_id"),
                    "filename": filename,
                    "content_type": content_type,
                    "data": blob,
                }
            )
        prepared.append(
            {
                "name": workspace["name"],
                "spaces": workspace["spaces"],
                "notes": planned_notes,
                "doc_map": document_map,
                "att_map": attachment_map,
                "attachments_prepared": prepared_attachments,
            }
        )

    uploaded_keys: list[str] = []
    created_workspace = workspace_id is None
    try:
        if workspace_id is None:
            tenant_id = new_uuid7()
            workspace_name = (
                _clean_workspace_name(name)
                or _clean_workspace_name(parsed[0]["name"])
                or "Imported workspace"
            )
            async with user_transaction(engine, principal.user_id) as conn:
                slug = await unique_tenant_slug(
                    conn, workspace_name, f"{principal.email}-{tenant_id}"
                )
                await conn.execute(
                    insert(tenants).values(
                        id=tenant_id,
                        slug=slug,
                        name=workspace_name,
                        settings={},
                    )
                )
                await conn.execute(
                    text("select set_config('app.tenant_id', :tid, true)"),
                    {"tid": str(tenant_id)},
                )
                await conn.execute(
                    insert(memberships).values(
                        tenant_id=tenant_id,
                        user_id=principal.user_id,
                        role="owner",
                        status="active",
                    )
                )
                await record_audit(
                    conn,
                    tenant_id=tenant_id,
                    actor_user_id=principal.user_id,
                    action="workspace.created",
                    target_type="tenant",
                    target_id=str(tenant_id),
                    metadata={"name": workspace_name, "slug": slug, "source": "import"},
                )
                counts = await _insert_parsed_workspaces(
                    conn,
                    tenant_id=tenant_id,
                    principal=principal,
                    prepared=prepared,
                    storage=storage,
                    uploaded_keys=uploaded_keys,
                )
                await record_audit(
                    conn,
                    tenant_id=tenant_id,
                    actor_user_id=principal.user_id,
                    action="workspace.imported",
                    target_type="tenant",
                    target_id=str(tenant_id),
                    metadata=counts,
                )
        else:
            tenant_id = workspace_id
            async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
                row = (
                    (
                        await conn.execute(
                            select(tenants.c.name).where(
                                tenants.c.id == tenant_id,
                                tenants.c.deleted_at.is_(None),
                            )
                        )
                    )
                    .mappings()
                    .first()
                )
                if row is None:
                    raise ProblemException(404, "workspace-not-found", "Workspace not found")
                workspace_name = str(row["name"])
                counts = await _insert_parsed_workspaces(
                    conn,
                    tenant_id=tenant_id,
                    principal=principal,
                    prepared=prepared,
                    storage=storage,
                    uploaded_keys=uploaded_keys,
                )
                await record_audit(
                    conn,
                    tenant_id=tenant_id,
                    actor_user_id=principal.user_id,
                    action="workspace.imported",
                    target_type="tenant",
                    target_id=str(tenant_id),
                    metadata=counts,
                )
    except Exception:
        if storage is not None:
            for key in uploaded_keys:
                storage.delete_object(key)
        raise

    return {
        "workspace_id": str(tenant_id),
        "workspace_name": workspace_name,
        "created_workspace": created_workspace,
        "notes_imported": counts["notes"],
        "attachments_imported": counts["attachments"],
        "spaces_created": counts["spaces_created"],
    }
