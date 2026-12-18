from __future__ import annotations

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from app.attachments.policy import IMAGE_MIME_TYPES, preview_s3_key
from app.attachments.preview import make_preview
from app.attachments.storage import StorageLike
from app.models import attachments
from app.tenancy import tenant_transaction


async def generate_attachment_preview(
    engine: AsyncEngine,
    storage: StorageLike,
    tenant_id: str | uuid.UUID,
    attachment_id: str | uuid.UUID,
) -> dict:
    tid = uuid.UUID(str(tenant_id))
    aid = uuid.UUID(str(attachment_id))
    async with tenant_transaction(engine, tid, uuid.UUID(int=0)) as conn:
        row = (
            (
                await conn.execute(
                    select(attachments).where(
                        attachments.c.id == aid,
                        attachments.c.tenant_id == tid,
                        attachments.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
        if row is None or row["status"] != "ready":
            return {"status": "skipped"}
        if row["content_type"] not in IMAGE_MIME_TYPES:
            return {"status": "skipped"}
        if row["preview_key"]:
            return {"status": "exists"}
        data, _ = storage.get_object(row["s3_key"])
        preview = make_preview(data)
        key = preview_s3_key(str(tid), str(aid))
        storage.put_object(key, preview, "image/png")
        await conn.execute(
            update(attachments)
            .where(attachments.c.id == aid, attachments.c.tenant_id == tid)
            .values(preview_key=key, updated_at=func.now())
        )
    return {"status": "generated"}
