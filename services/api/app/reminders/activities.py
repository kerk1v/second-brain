from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from app.ids import new_uuid7
from app.models import documents, notifications, reminders
from app.preferences.router import load_preferences
from app.reminders.service import next_delivery_time
from app.tenancy import tenant_transaction


async def deliver_reminder(
    engine: AsyncEngine, tenant_id: str | uuid.UUID, reminder_id: str | uuid.UUID
) -> dict:
    tid = uuid.UUID(str(tenant_id))
    rid = uuid.UUID(str(reminder_id))
    now = datetime.now(UTC)
    async with tenant_transaction(engine, tid, uuid.UUID(int=0)) as conn:
        reminder = (
            (
                await conn.execute(
                    select(reminders).where(reminders.c.id == rid, reminders.c.tenant_id == tid)
                )
            )
            .mappings()
            .first()
        )
        if reminder is None:
            return {"status": "not_found"}
        if reminder["status"] != "scheduled":
            return {"status": reminder["status"]}
        prefs = await load_preferences(conn, tid, reminder["user_id"])
        deliver_at = next_delivery_time(now, prefs)
        if deliver_at > now + timedelta(seconds=1):
            return {
                "status": "deferred",
                "wait_seconds": (deliver_at - now).total_seconds(),
            }
        title = "Reminder"
        body = reminder["message"] or ""
        if not body and reminder["document_id"] is not None:
            doc_title = (
                await conn.execute(
                    select(documents.c.title).where(
                        documents.c.id == reminder["document_id"],
                        documents.c.tenant_id == tid,
                        documents.c.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            body = doc_title or ""
        await conn.execute(
            insert(notifications).values(
                id=new_uuid7(),
                tenant_id=tid,
                user_id=reminder["user_id"],
                reminder_id=rid,
                title=title,
                body=body,
            )
        )
        await conn.execute(
            update(reminders)
            .where(reminders.c.id == rid, reminders.c.tenant_id == tid)
            .values(
                status="delivered",
                delivered_at=now,
                updated_at=func_now(),
            )
        )
    return {"status": "delivered"}


def func_now():
    from sqlalchemy import func

    return func.now()
