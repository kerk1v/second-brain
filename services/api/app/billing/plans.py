from __future__ import annotations

import json
import re
import uuid
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.errors import ProblemException
from app.models import (
    attachments,
    documents,
    memberships,
    plan_catalog,
    user_billing,
    users,
    workspace_invitations,
)

DEFAULT_PLANS: dict[str, dict[str, Any]] = {
    "free": {
        "id": "free",
        "label": "Free",
        "description": "Small personal workspace with local features only.",
        "max_members": 1,
        "max_documents": 500,
        "storage_bytes": 100 * 1024 * 1024,
        "monthly_price_usd": 0.0,
        "yearly_price_usd": 0.0,
        "trial_days": 0,
        "is_active": True,
        "position": 0,
        "access_policy": "public",
    },
    "pro": {
        "id": "pro",
        "label": "Pro",
        "description": "For individuals who want more room.",
        "max_members": 1,
        "max_documents": 10_000,
        "storage_bytes": 5 * 1024 * 1024 * 1024,
        "monthly_price_usd": 8.0,
        "yearly_price_usd": 80.0,
        "trial_days": 14,
        "is_active": True,
        "position": 1,
        "access_policy": "public",
    },
    "team": {
        "id": "team",
        "label": "Team",
        "description": "Shared workspace with members and larger limits.",
        "max_members": 25,
        "max_documents": 50_000,
        "storage_bytes": 50 * 1024 * 1024 * 1024,
        "monthly_price_usd": 20.0,
        "yearly_price_usd": 200.0,
        "trial_days": 14,
        "is_active": True,
        "position": 2,
        "access_policy": "public",
    },
    "socios-aspathi": {
        "id": "socios-aspathi",
        "label": "Socios ASPATHI",
        "description": "Invitation-only plan for designated ASPATHI members.",
        "max_members": 25,
        "max_documents": 50_000,
        "storage_bytes": 50 * 1024 * 1024 * 1024,
        "monthly_price_usd": 0.0,
        "yearly_price_usd": 0.0,
        "trial_days": 0,
        "is_active": True,
        "position": 3,
        "access_policy": "granted",
    },
}
DEFAULT_PLAN = "free"
SUBSCRIPTION_STATUSES = ("active", "trialing", "past_due", "canceled", "paused")
LIMIT_KEYS = ("max_members", "max_documents", "storage_bytes")
ACCESS_POLICIES = ("public", "admin_only", "granted")
PRICE_KEYS = ("monthly_price_usd", "yearly_price_usd")
PLAN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")


def normalize_plan_row(row: Any) -> dict[str, Any]:
    data = dict(row)
    return {
        "id": str(data["id"]),
        "label": str(data.get("label") or data["id"]),
        "description": str(data.get("description") or ""),
        "max_members": int(data.get("max_members") or 0),
        "max_documents": int(data.get("max_documents") or 0),
        "storage_bytes": int(data.get("storage_bytes") or 0),
        "monthly_price_usd": float(data.get("monthly_price_usd") or 0),
        "yearly_price_usd": float(data.get("yearly_price_usd") or 0),
        "trial_days": int(data.get("trial_days") or 0),
        "is_active": bool(data.get("is_active", True)),
        "position": int(data.get("position") or 0),
        "access_policy": str(data.get("access_policy") or "public"),
    }


def default_catalog() -> dict[str, dict[str, Any]]:
    return {key: dict(value) for key, value in DEFAULT_PLANS.items()}


async def load_plan_catalog(conn: AsyncConnection) -> dict[str, dict[str, Any]]:
    rows = (
        (
            await conn.execute(
                select(plan_catalog).order_by(plan_catalog.c.position, plan_catalog.c.id)
            )
        )
        .mappings()
        .all()
    )
    if not rows:
        return default_catalog()
    return {row["id"]: normalize_plan_row(row) for row in rows}


def resolve_plan(
    settings: dict[str, Any] | None, catalog: dict[str, dict[str, Any]] | None = None
) -> str:
    plans = catalog or DEFAULT_PLANS
    if isinstance(settings, dict):
        plan = settings.get("plan")
        if isinstance(plan, str) and plan in plans:
            return plan
    if DEFAULT_PLAN in plans:
        return DEFAULT_PLAN
    return next(iter(plans))


def entitlements_for(
    settings: dict[str, Any] | None, catalog: dict[str, dict[str, Any]] | None = None
) -> dict[str, Any]:
    plans = catalog or DEFAULT_PLANS
    plan = resolve_plan(settings, plans)
    source = plans[plan]
    limits: dict[str, Any] = {
        "plan": plan,
        "label": source.get("label", plan),
        "max_members": int(source["max_members"]),
        "max_documents": int(source["max_documents"]),
        "storage_bytes": int(source["storage_bytes"]),
        "monthly_price_usd": float(source.get("monthly_price_usd", 0)),
        "yearly_price_usd": float(source.get("yearly_price_usd", 0)),
        "trial_days": int(source.get("trial_days", 0)),
    }
    overrides = settings.get("feature_overrides") if isinstance(settings, dict) else None
    if isinstance(overrides, dict):
        for key in LIMIT_KEYS:
            value = overrides.get(key)
            if isinstance(value, (int, float)) and value >= 0:
                limits[key] = int(value)
    return limits


DEFAULT_BILLING: dict[str, Any] = {
    "plan": DEFAULT_PLAN,
    "subscription_status": "active",
    "plan_source": None,
    "billing_interval": None,
    "stripe_customer_id": None,
    "stripe_subscription_id": None,
    "current_period_end": None,
    "trial_ends_at": None,
    "trial_used": False,
    "feature_overrides": {},
}


def normalize_billing_row(row: Any) -> dict[str, Any]:
    data = dict(row)
    overrides = data.get("feature_overrides")
    return {
        **DEFAULT_BILLING,
        **data,
        "plan": str(data.get("plan") or DEFAULT_PLAN),
        "subscription_status": str(data.get("subscription_status") or "active"),
        "trial_used": bool(data.get("trial_used")),
        "feature_overrides": dict(overrides) if isinstance(overrides, dict) else {},
    }


def default_billing(user_id: uuid.UUID | None = None) -> dict[str, Any]:
    return {**DEFAULT_BILLING, "user_id": user_id, "feature_overrides": {}}


def billing_settings(billing: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(billing, dict):
        return {"plan": DEFAULT_PLAN, "feature_overrides": {}}
    return {
        "plan": str(billing.get("plan") or DEFAULT_PLAN),
        "feature_overrides": billing.get("feature_overrides") or {},
    }


async def ensure_user_billing(conn: AsyncConnection, user_id: uuid.UUID) -> None:
    await conn.execute(
        pg_insert(user_billing)
        .values(user_id=user_id, plan=DEFAULT_PLAN)
        .on_conflict_do_nothing(index_elements=["user_id"])
    )


async def get_user_billing(conn: AsyncConnection, user_id: uuid.UUID) -> dict[str, Any]:
    row = (
        (
            await conn.execute(
                select(user_billing).where(user_billing.c.user_id == user_id)
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        return default_billing(user_id)
    return normalize_billing_row(row)


async def update_user_billing(
    conn: AsyncConnection, user_id: uuid.UUID, values: dict[str, Any]
) -> dict[str, Any]:
    allowed = {
        "plan",
        "subscription_status",
        "plan_source",
        "billing_interval",
        "stripe_customer_id",
        "stripe_subscription_id",
        "current_period_end",
        "trial_ends_at",
        "trial_used",
        "feature_overrides",
    }
    payload = {key: value for key, value in values.items() if key in allowed}
    if not payload:
        return await get_user_billing(conn, user_id)
    statement = pg_insert(user_billing).values(user_id=user_id, **payload)
    statement = statement.on_conflict_do_update(
        index_elements=["user_id"],
        set_={**payload, "updated_at": func.now()},
    )
    await conn.execute(statement)
    return await get_user_billing(conn, user_id)


async def workspace_owner_id(conn: AsyncConnection, tenant_id: uuid.UUID) -> uuid.UUID | None:
    value = (
        await conn.execute(
            text("select workspace_owner_id(:tid)"), {"tid": str(tenant_id)}
        )
    ).scalar_one_or_none()
    if value is None:
        return None
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


async def workspace_owner(
    conn: AsyncConnection, tenant_id: uuid.UUID
) -> dict[str, Any] | None:
    owner_id = await workspace_owner_id(conn, tenant_id)
    if owner_id is None:
        return None
    row = (
        (
            await conn.execute(
                select(users.c.id, users.c.email, users.c.display_name).where(
                    users.c.id == owner_id
                )
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        return None
    return {
        "user_id": row["id"],
        "email": row["email"],
        "display_name": row["display_name"],
    }


async def user_owned_usage(conn: AsyncConnection, user_id: uuid.UUID) -> dict[str, Any]:
    raw = (
        await conn.execute(
            text("select user_owned_usage(:uid)::text"), {"uid": str(user_id)}
        )
    ).scalar_one()
    usage = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(usage, dict):
        usage = {}
    return {
        "workspaces": int(usage.get("workspaces") or 0),
        "documents": int(usage.get("documents") or 0),
        "members": int(usage.get("members") or 0),
        "pending_invitations": int(usage.get("pending_invitations") or 0),
        "storage_bytes": int(usage.get("storage_bytes") or 0),
    }


async def _tenant_document_count(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
    value = (
        await conn.execute(
            select(func.count())
            .select_from(documents)
            .where(documents.c.tenant_id == tenant_id, documents.c.deleted_at.is_(None))
        )
    ).scalar_one()
    return int(value or 0)


async def _tenant_member_count(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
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


async def _tenant_pending_invitations(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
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


async def _tenant_storage_bytes(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
    value = (
        await conn.execute(
            select(func.coalesce(func.sum(attachments.c.size_bytes), 0)).where(
                attachments.c.tenant_id == tenant_id,
                attachments.c.deleted_at.is_(None),
                attachments.c.status.not_in(["failed", "deleted"]),
            )
        )
    ).scalar_one()
    return int(value or 0)


async def owned_usage_for_tenant(
    conn: AsyncConnection, tenant_id: uuid.UUID
) -> dict[str, Any]:
    """Usage summed over every workspace owned by this workspace's primary owner."""
    owner_id = await workspace_owner_id(conn, tenant_id)
    if owner_id is not None:
        return await user_owned_usage(conn, owner_id)
    return {
        "workspaces": 1,
        "documents": await _tenant_document_count(conn, tenant_id),
        "members": await _tenant_member_count(conn, tenant_id),
        "pending_invitations": await _tenant_pending_invitations(conn, tenant_id),
        "storage_bytes": await _tenant_storage_bytes(conn, tenant_id),
    }


async def tenant_entitlements(conn: AsyncConnection, tenant_id: uuid.UUID) -> dict[str, Any]:
    owner_id = await workspace_owner_id(conn, tenant_id)
    billing = (
        await get_user_billing(conn, owner_id) if owner_id is not None else default_billing()
    )
    catalog = await load_plan_catalog(conn)
    return entitlements_for(billing_settings(billing), catalog)


async def storage_quota_bytes(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
    entitlements = await tenant_entitlements(conn, tenant_id)
    return int(entitlements["storage_bytes"])


async def count_documents(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
    return (await owned_usage_for_tenant(conn, tenant_id))["documents"]


async def count_active_members(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
    return (await owned_usage_for_tenant(conn, tenant_id))["members"]


async def count_pending_invitations(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
    return (await owned_usage_for_tenant(conn, tenant_id))["pending_invitations"]


async def used_storage_bytes(conn: AsyncConnection, tenant_id: uuid.UUID) -> int:
    return (await owned_usage_for_tenant(conn, tenant_id))["storage_bytes"]


async def ensure_can_add_document(conn: AsyncConnection, tenant_id: uuid.UUID) -> None:
    limits = await tenant_entitlements(conn, tenant_id)
    usage = await owned_usage_for_tenant(conn, tenant_id)
    if int(usage["documents"]) >= int(limits["max_documents"]):
        raise ProblemException(
            403,
            "plan-limit-reached",
            "Your workspaces have reached the document limit for the current plan",
            plan=limits["plan"],
        )


async def ensure_can_add_member(
    conn: AsyncConnection, tenant_id: uuid.UUID, *, include_invitations: bool = False
) -> None:
    limits = await tenant_entitlements(conn, tenant_id)
    usage = await owned_usage_for_tenant(conn, tenant_id)
    used = int(usage["members"])
    if include_invitations:
        used += int(usage["pending_invitations"])
    if used >= int(limits["max_members"]):
        raise ProblemException(
            403,
            "plan-limit-reached",
            "Your workspaces have reached the member limit for the current plan",
            plan=limits["plan"],
        )


def plan_access_policy(plan: dict[str, Any] | None) -> str:
    if not isinstance(plan, dict):
        return "public"
    policy = plan.get("access_policy") or "public"
    return policy if policy in ACCESS_POLICIES else "public"


async def active_grant_plan_ids(
    conn: AsyncConnection, user_id: uuid.UUID | None
) -> set[str]:
    """Plan ids for which the user holds a non-revoked, non-expired grant."""
    if user_id is None:
        return set()
    from app.models import plan_grants

    rows = (
        await conn.execute(
            select(plan_grants.c.plan_id).where(
                plan_grants.c.user_id == user_id,
                plan_grants.c.revoked_at.is_(None),
                (plan_grants.c.expires_at.is_(None))
                | (plan_grants.c.expires_at > func.now()),
            )
        )
    ).scalars().all()
    return {str(value) for value in rows}


async def has_active_grant(
    conn: AsyncConnection, plan_id: str, user_id: uuid.UUID | None
) -> bool:
    return plan_id in await active_grant_plan_ids(conn, user_id)
