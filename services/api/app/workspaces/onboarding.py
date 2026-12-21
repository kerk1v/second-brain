from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import func, select

from app.ai.service import fetch_workspace_settings
from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.models import documents, memberships, pins
from app.preferences.router import load_preferences
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/onboarding", tags=["onboarding"])


class OnboardingStatus(BaseModel):
    has_document: bool
    has_pinned: bool
    member_count: int
    ai_configured: bool
    dismissed: bool


@router.get("", response_model=OnboardingStatus)
async def get_onboarding(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> OnboardingStatus:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        docs = (
            await conn.execute(
                select(func.count())
                .select_from(documents)
                .where(
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                )
            )
        ).scalar_one()
        pinned = (
            await conn.execute(
                select(pins.c.document_id)
                .where(pins.c.tenant_id == tenant_id, pins.c.user_id == principal.user_id)
                .limit(1)
            )
        ).first()
        members = (
            await conn.execute(
                select(func.count())
                .select_from(memberships)
                .where(
                    memberships.c.tenant_id == tenant_id,
                    memberships.c.status == "active",
                )
            )
        ).scalar_one()
        ws = await fetch_workspace_settings(conn, tenant_id)
        prefs = await load_preferences(conn, tenant_id, principal.user_id)
    return OnboardingStatus(
        has_document=int(docs or 0) > 0,
        has_pinned=pinned is not None,
        member_count=int(members or 0),
        ai_configured=bool(ws.get("assistant_enabled") and ws.get("default_provider")),
        dismissed=bool(prefs.onboarding_dismissed),
    )
