from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, insert, select, update

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.documents.schemas import TagOut
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import tags
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/tags", tags=["tags"])


class TagDetail(TagOut):
    created_at: datetime


class TagCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    color: str | None = Field(default=None, max_length=20)


@router.get("", response_model=list[TagDetail])
async def list_tags(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> list[TagDetail]:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        rows = (
            (
                await conn.execute(
                    select(tags.c.id, tags.c.name, tags.c.color, tags.c.created_at)
                    .where(tags.c.tenant_id == tenant_id)
                    .order_by(func.lower(tags.c.name))
                )
            )
            .mappings()
            .all()
        )
    return [TagDetail.model_validate(dict(row)) for row in rows]


@router.post("", response_model=TagDetail, status_code=201)
async def create_tag(
    tenant_id: uuid.UUID,
    payload: TagCreate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> TagDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    name = " ".join(payload.name.split()).strip()
    if not name:
        raise ProblemException(422, "validation-error", "Tag name is required")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        existing = (
            (
                await conn.execute(
                    select(tags).where(
                        tags.c.tenant_id == tenant_id,
                        func.lower(tags.c.name) == name.lower(),
                    )
                )
            )
            .mappings()
            .first()
        )
        if existing is not None:
            if payload.color is not None and payload.color != existing["color"]:
                existing = (
                    (
                        await conn.execute(
                            update(tags)
                            .where(tags.c.id == existing["id"])
                            .values(color=payload.color)
                            .returning(tags)
                        )
                    )
                    .mappings()
                    .one()
                )
            return TagDetail.model_validate(dict(existing))
        row = (
            (
                await conn.execute(
                    insert(tags)
                    .values(
                        id=new_uuid7(),
                        tenant_id=tenant_id,
                        name=name,
                        color=payload.color,
                    )
                    .returning(tags)
                )
            )
            .mappings()
            .one()
        )
    return TagDetail.model_validate(dict(row))


@router.delete("/{tag_id}", status_code=204)
async def delete_tag(
    tenant_id: uuid.UUID,
    tag_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        result = await conn.execute(
            delete(tags)
            .where(tags.c.id == tag_id, tags.c.tenant_id == tenant_id)
            .returning(tags.c.id)
        )
        if result.first() is None:
            raise ProblemException(404, "tag-not-found", "Tag not found")
    return Response(status_code=204)
