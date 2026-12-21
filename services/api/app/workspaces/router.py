from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.auth.dependencies import get_engine, get_principal
from app.auth.principal import Principal
from app.models import memberships, tenants, users
from app.tenancy import user_transaction

router = APIRouter(prefix="/v1", tags=["me"])


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    is_operator: bool = False


class WorkspaceOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    role: str


class MeResponse(BaseModel):
    user: UserOut
    workspaces: list[WorkspaceOut]


@router.get("/me", response_model=MeResponse)
async def get_me(
    request: Request, principal: Annotated[Principal, Depends(get_principal)]
) -> MeResponse:
    engine = get_engine(request)
    async with user_transaction(engine, principal.user_id) as conn:
        rows = (
            (
                await conn.execute(
                    select(
                        tenants.c.id,
                        tenants.c.slug,
                        tenants.c.name,
                        memberships.c.role,
                    )
                    .select_from(memberships.join(tenants, memberships.c.tenant_id == tenants.c.id))
                    .where(
                        memberships.c.user_id == principal.user_id,
                        memberships.c.status == "active",
                        tenants.c.deleted_at.is_(None),
                    )
                    .order_by(tenants.c.created_at, tenants.c.id)
                )
            )
            .mappings()
            .all()
        )
    async with user_transaction(engine, principal.user_id) as conn:
        operator_row = (
            await conn.execute(
                select(users.c.is_operator).where(users.c.id == principal.user_id)
            )
        ).first()
    return MeResponse(
        user=UserOut(
            id=principal.user_id,
            email=principal.email,
            display_name=principal.display_name,
            is_operator=bool(operator_row[0]) if operator_row else False,
        ),
        workspaces=[
            WorkspaceOut(id=row["id"], slug=row["slug"], name=row["name"], role=row["role"])
            for row in rows
        ],
    )
