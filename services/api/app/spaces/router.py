from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, insert, select, update

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import documents, spaces
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/spaces", tags=["spaces"])


class SpaceOut(BaseModel):
    id: uuid.UUID
    name: str
    icon: str | None = None
    position: int
    created_at: datetime


class SpaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    icon: str | None = Field(default=None, max_length=40)
    position: int = Field(default=0, ge=0, le=10000)


class SpaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    icon: str | None = Field(default=None, max_length=40)
    position: int | None = Field(default=None, ge=0, le=10000)


@router.get("", response_model=list[SpaceOut])
async def list_spaces(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> list[SpaceOut]:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        rows = (
            (
                await conn.execute(
                    select(
                        spaces.c.id,
                        spaces.c.name,
                        spaces.c.icon,
                        spaces.c.position,
                        spaces.c.created_at,
                    )
                    .where(
                        spaces.c.tenant_id == tenant_id,
                        spaces.c.deleted_at.is_(None),
                    )
                    .order_by(spaces.c.position, spaces.c.created_at)
                )
            )
            .mappings()
            .all()
        )
    return [SpaceOut.model_validate(dict(row)) for row in rows]


@router.post("", response_model=SpaceOut, status_code=201)
async def create_space(
    tenant_id: uuid.UUID,
    payload: SpaceCreate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> SpaceOut:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    space_id = new_uuid7()
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    insert(spaces)
                    .values(
                        id=space_id,
                        tenant_id=tenant_id,
                        name=payload.name.strip(),
                        icon=payload.icon,
                        position=payload.position,
                    )
                    .returning(spaces)
                )
            )
            .mappings()
            .one()
        )
    return SpaceOut.model_validate(dict(row))


@router.patch("/{space_id}", response_model=SpaceOut)
async def update_space(
    tenant_id: uuid.UUID,
    space_id: uuid.UUID,
    payload: SpaceUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> SpaceOut:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    values: dict = {}
    if payload.name is not None:
        values["name"] = payload.name.strip()
    if payload.icon is not None:
        values["icon"] = payload.icon
    if payload.position is not None:
        values["position"] = payload.position
    if not values:
        raise ProblemException(422, "validation-error", "No changes provided")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    update(spaces)
                    .where(
                        spaces.c.id == space_id,
                        spaces.c.tenant_id == tenant_id,
                        spaces.c.deleted_at.is_(None),
                    )
                    .values(**values)
                    .returning(spaces)
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        raise ProblemException(404, "space-not-found", "Space not found")
    return SpaceOut.model_validate(dict(row))


@router.delete("/{space_id}", status_code=204)
async def delete_space(
    tenant_id: uuid.UUID,
    space_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            await conn.execute(
                update(spaces)
                .where(
                    spaces.c.id == space_id,
                    spaces.c.tenant_id == tenant_id,
                    spaces.c.deleted_at.is_(None),
                )
                .values(deleted_at=func.now())
                .returning(spaces.c.id)
            )
        ).first()
        if row is None:
            raise ProblemException(404, "space-not-found", "Space not found")
        await conn.execute(
            update(documents)
            .where(
                documents.c.tenant_id == tenant_id,
                documents.c.space_id == space_id,
            )
            .values(space_id=None, inbox=True)
        )
    return Response(status_code=204)
