"""Built-in PARA/CODE smart lists (counts for the Notes view)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.models import documents, spaces
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/smart-lists", tags=["smart-lists"])


class SmartListItem(BaseModel):
    id: str
    count: int


class SmartListResponse(BaseModel):
    items: list[SmartListItem]


async def _count(conn: AsyncConnection, stmt) -> int:  # noqa: ANN001
    value = (await conn.execute(stmt)).scalar_one()
    return int(value or 0)


@router.get("", response_model=SmartListResponse)
async def get_smart_lists(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> SmartListResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    base = [
        documents.c.tenant_id == tenant_id,
        documents.c.deleted_at.is_(None),
    ]
    counts: dict[str, int] = {}
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        counts["inbox"] = await _count(
            conn,
            select(func.count())
            .select_from(documents)
            .where(
                *base,
                documents.c.inbox.is_(True),
                documents.c.archived_at.is_(None),
            ),
        )
        for key, kind in (("projects", "project"), ("areas", "area"), ("resources", "resource")):
            stmt = (
                select(func.count())
                .select_from(documents.join(
                    spaces,
                    (spaces.c.id == documents.c.space_id)
                    & (spaces.c.tenant_id == documents.c.tenant_id),
                ))
                .where(
                    *base,
                    documents.c.archived_at.is_(None),
                    spaces.c.deleted_at.is_(None),
                    spaces.c.archived_at.is_(None),
                    spaces.c.kind == kind,
                )
            )
            if kind == "project":
                stmt = stmt.where(spaces.c.status == "active")
            counts[key] = await _count(conn, stmt)
        archive_stmt = (
            select(func.count(func.distinct(documents.c.id)))
            .select_from(documents.outerjoin(
                spaces,
                (spaces.c.id == documents.c.space_id)
                & (spaces.c.tenant_id == documents.c.tenant_id),
            ))
            .where(
                *base,
                or_(
                    documents.c.archived_at.is_not(None),
                    spaces.c.kind == "archive",
                    spaces.c.archived_at.is_not(None),
                ),
            )
        )
        counts["archive"] = await _count(conn, archive_stmt)
        counts["distilled"] = await _count(
            conn,
            select(func.count())
            .select_from(documents)
            .where(
                *base,
                documents.c.archived_at.is_(None),
                documents.c.summary.is_not(None),
                func.length(func.trim(documents.c.summary)) > 0,
            ),
        )
    order = ("inbox", "projects", "areas", "resources", "distilled", "archive")
    return SmartListResponse(
        items=[SmartListItem(id=key, count=counts.get(key, 0)) for key in order]
    )
