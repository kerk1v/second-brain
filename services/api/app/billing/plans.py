from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.errors import ProblemException
from app.models import attachments, documents, memberships, tenants, workspace_invitations

PLANS: dict[str, dict[str, Any]] = {
    "free": {
        "label": "Free",
        "max_members": 1,
        "max_documents": 500,
        "storage_bytes": 100 * 1024 * 1024,
    },
    "pro": {
        "label": "Pro",
        "max_members": 1,
        "max_documents": 10_000,
        "storage_bytes": 5 * 1024 * 1024 * 1024,
    },
    "team": {
        "label": "Team",
        "max_members": 25,
        "max_documents": 50_000,
        "storage_bytes": 50 * 1024 * 1024 * 1024,
    },
}
DEFAULT_PLAN = "free"
SUBSCRIPTION_STATUSES = ("active", "trialing", "past_due", "canceled", "paused")
LIMIT_KEYS = ("max_members", "max_documents", "storage_bytes")


def resolve_plan(settings: dict[str, Any] | None) -> str:
    if isinstance(settings, dict):
        plan = settings.get("plan")
        if isinstance(plan, str) and plan in PLANS:
            return plan
    return DEFAULT_PLAN


def entitlements_for(settings: dict[str, Any] | None) -> dict[str, Any]:
    plan = resolve_plan(settings)
    limits = dict(PLANS[plan])
    limits["plan"] = plan
    overrides = settings.get("feature_overrides") if isinstance(settings, dict) else None
    if isinstance(overrides, dict):
        for key in LIMIT_KEYS:
            value = overrides.get(key)
            if isinstance(value, (int, float)) and value >= 0:
                limits[key] = int(value)
    return limits


async def fetch_tenant_settings(conn: AsyncConnection, tenant_id: uuid.UUID) -> dict[str, Any]:
    row = (
        await conn.execute(select(tenants.c.settings).where(tenants.c.id == tenant_id))
    ).scalar_one_or_none()
    return dict(row) if isinstance(row, dict) else {}


async def tenant_entitlements(conn: AsyncConnection, tenant_id: uuid.UUID) -> dict[str, Any]:
    return entitlements_for(await fetch_tenant_settings(conn, tenant_id))


async def storage_quota_bytes(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
    settings = await fetch_tenant_settings(conn, tenant_id)
    if isinstance(settings.get("storage_quota_bytes"), (int, float)):
        return int(settings["storage_quota_bytes"])
    return int(entitlements_for(settings)["storage_bytes"])


async def count_documents(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
    value = (
        await conn.execute(
            select(func.count())
            .select_from(documents)
            .where(documents.c.tenant_id == tenant_id, documents.c.deleted_at.is_(None))
        )
    ).scalar_one()
    return int(value or 0)


async def count_active_members(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
    value = (
        await conn.execute(
            select(func.count())
            .select_from(memberships)
            .where(
                memberships.c.tenant_id == tenant_id,
                memberships.c.status == "active",
            )
        )
    ).scalar_one()
    return int(value or 0)


async def count_pending_invitations(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
    value = (
        await conn.execute(
            select(func.count())
            .select_from(workspace_invitations)
            .where(
                workspace_invitations.c.tenant_id == tenant_id,
                workspace_invitations.c.status == "pending",
                workspace_invitations.c.expires_at > func.now(),
            )
        )
    ).scalar_one()
    return int(value or 0)


async def used_storage_bytes(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
    value = (
        await conn.execute(
            select(func.coalesce(func.sum(attachments.c.size_bytes), 0)).where(
                attachments.c.tenant_id == tenant_id,
                attachments.c.deleted_at.is_(None),
            )
        )
    ).scalar_one()
    return int(value or 0)


async def ensure_can_add_document(conn: AsyncConnection, tenant_id: uuid.UUID) -> None:
    limits = await tenant_entitlements(conn, tenant_id)
    if await count_documents(conn, tenant_id) >= int(limits["max_documents"]):
        raise ProblemException(
            403,
            "plan-limit-reached",
            "This workspace has reached its document limit for the current plan",
            plan=limits["plan"],
        )


async def ensure_can_add_member(
    conn: AsyncConnection, tenant_id: uuid.UUID, *, include_invitations: bool = False
) -> None:
    limits = await tenant_entitlements(conn, tenant_id)
    used = await count_active_members(conn, tenant_id)
    if include_invitations:
        used += await count_pending_invitations(conn, tenant_id)
    if used >= int(limits["max_members"]):
        raise ProblemException(
            403,
            "plan-limit-reached",
            "This workspace has reached its member limit for the current plan",
            plan=limits["plan"],
        )
