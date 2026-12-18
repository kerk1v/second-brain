from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import func, select, update

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.errors import ProblemException
from app.models import notifications
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/notifications", tags=["notifications"])


class NotificationOut(BaseModel):
    id: uuid.UUID
    title: str
    body: str
    reminder_id: uuid.UUID | None = None
    created_at: datetime
    read_at: datetime | None = None


class NotificationList(BaseModel):
    items: list[NotificationOut]
    unread_count: int


@router.get("", response_model=NotificationList)
async def list_notifications(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> NotificationList:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        rows = (
            (
                await conn.execute(
                    select(notifications)
                    .where(
                        notifications.c.tenant_id == tenant_id,
                        notifications.c.user_id == principal.user_id,
                    )
                    .order_by(notifications.c.created_at.desc())
                    .limit(50)
                )
            )
            .mappings()
            .all()
        )
        unread = (
            await conn.execute(
                select(func.count())
                .select_from(notifications)
                .where(
                    notifications.c.tenant_id == tenant_id,
                    notifications.c.user_id == principal.user_id,
                    notifications.c.read_at.is_(None),
                )
            )
        ).scalar_one()
    return NotificationList(
        items=[NotificationOut.model_validate(dict(row)) for row in rows],
        unread_count=int(unread),
    )


@router.post("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(
    tenant_id: uuid.UUID,
    notification_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> NotificationOut:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    update(notifications)
                    .where(
                        notifications.c.id == notification_id,
                        notifications.c.tenant_id == tenant_id,
                        notifications.c.user_id == principal.user_id,
                    )
                    .values(read_at=func.now())
                    .returning(notifications)
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        raise ProblemException(404, "notification-not-found", "Notification not found")
    return NotificationOut.model_validate(dict(row))
