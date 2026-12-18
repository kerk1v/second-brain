from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, insert, select, update

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import documents, reminders
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/reminders", tags=["reminders"])


class ReminderCreate(BaseModel):
    message: str = Field(default="", max_length=2000)
    remind_at: datetime
    timezone: str = Field(default="UTC", max_length=64)
    document_id: uuid.UUID | None = None

    @field_validator("timezone")
    @classmethod
    def _check_tz(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Unknown timezone") from exc
        return value


class ReminderOut(BaseModel):
    id: uuid.UUID
    message: str
    remind_at: datetime
    timezone: str
    status: str
    document_id: uuid.UUID | None = None
    created_at: datetime
    delivered_at: datetime | None = None


def _scheduler(request: Request):
    return getattr(request.app.state, "scheduler", None)


@router.get("", response_model=list[ReminderOut])
async def list_reminders(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> list[ReminderOut]:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        rows = (
            (
                await conn.execute(
                    select(reminders)
                    .where(
                        reminders.c.tenant_id == tenant_id,
                        reminders.c.user_id == principal.user_id,
                    )
                    .order_by(reminders.c.remind_at.desc())
                )
            )
            .mappings()
            .all()
        )
    return [ReminderOut.model_validate(dict(row)) for row in rows]


@router.post("", response_model=ReminderOut, status_code=201)
async def create_reminder(
    tenant_id: uuid.UUID,
    payload: ReminderCreate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> ReminderOut:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    remind_at = payload.remind_at
    if remind_at.tzinfo is None:
        remind_at = remind_at.replace(tzinfo=ZoneInfo(payload.timezone))
    remind_at = remind_at.astimezone(UTC)
    reminder_id = new_uuid7()
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        if payload.document_id is not None:
            exists = (
                await conn.execute(
                    select(documents.c.id).where(
                        documents.c.id == payload.document_id,
                        documents.c.tenant_id == tenant_id,
                        documents.c.deleted_at.is_(None),
                    )
                )
            ).first()
            if exists is None:
                raise ProblemException(404, "document-not-found", "Document not found")
        row = (
            (
                await conn.execute(
                    insert(reminders)
                    .values(
                        id=reminder_id,
                        tenant_id=tenant_id,
                        user_id=principal.user_id,
                        document_id=payload.document_id,
                        message=payload.message.strip(),
                        remind_at=remind_at,
                        timezone=payload.timezone,
                        status="scheduled",
                    )
                    .returning(reminders)
                )
            )
            .mappings()
            .one()
        )
        scheduler = _scheduler(request)
        workflow_id = None
        if scheduler is not None:
            try:
                workflow_id = await scheduler.schedule_reminder(tenant_id, reminder_id, remind_at)
            except Exception:
                workflow_id = None
        if workflow_id:
            await conn.execute(
                update(reminders)
                .where(reminders.c.id == reminder_id)
                .values(workflow_id=workflow_id)
            )
            row = dict(row)
            row["workflow_id"] = workflow_id
    return ReminderOut.model_validate(dict(row))


@router.delete("/{reminder_id}", status_code=204)
async def cancel_reminder(
    tenant_id: uuid.UUID,
    reminder_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            await conn.execute(
                update(reminders)
                .where(
                    reminders.c.id == reminder_id,
                    reminders.c.tenant_id == tenant_id,
                    reminders.c.user_id == principal.user_id,
                    reminders.c.status == "scheduled",
                )
                .values(status="cancelled", updated_at=func.now())
                .returning(reminders.c.workflow_id)
            )
        ).first()
    if row is None:
        raise ProblemException(404, "reminder-not-found", "Reminder not found")
    scheduler = _scheduler(request)
    if scheduler is not None:
        try:
            await scheduler.cancel_reminder(row[0])
        except Exception:
            pass
    return Response(status_code=204)
