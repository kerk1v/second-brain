from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from app.accounts.audit import record_audit
from app.auth.dependencies import get_engine, get_principal
from app.auth.principal import Principal
from app.billing.plans import (
    LIMIT_KEYS,
    PLANS,
    SUBSCRIPTION_STATUSES,
    entitlements_for,
    resolve_plan,
)
from app.errors import ProblemException
from app.models import (
    attachments,
    audit_events,
    documents,
    memberships,
    tenants,
    users,
)
from app.tenancy import operator_transaction

router = APIRouter(prefix="/v1/admin", tags=["admin"])


async def require_operator(
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Principal:
    engine = get_engine(request)
    async with engine.connect() as conn:
        row = (
            (
                await conn.execute(
                    select(users.c.is_operator, users.c.deleted_at).where(
                        users.c.id == principal.user_id
                    )
                )
            )
            .mappings()
            .first()
        )
    if row is None or not row.get("is_operator") or row.get("deleted_at") is not None:
        raise ProblemException(403, "operator-required", "This area is for operators only")
    return principal


class TenantUsage(BaseModel):
    members: int
    documents: int
    storage_bytes: int


class TenantSummary(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    plan: str
    plan_label: str
    subscription_status: str
    trial_ends_at: str | None = None
    entitlements: dict[str, Any]
    usage: TenantUsage
    created_at: datetime
    deleted_at: datetime | None = None


class TenantListResponse(BaseModel):
    items: list[TenantSummary]


class TenantUpdate(BaseModel):
    plan: str | None = None
    subscription_status: str | None = None
    trial_ends_at: str | None = Field(default=None, max_length=40)
    overrides: dict[str, int | None] | None = None


class AdminUserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    is_operator: bool
    email_verified: bool
    workspaces: int
    created_at: datetime
    deleted_at: datetime | None = None


class AdminUserListResponse(BaseModel):
    items: list[AdminUserOut]


class AdminUserUpdate(BaseModel):
    disabled: bool | None = None
    is_operator: bool | None = None


class AuditEventOut(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    action: str
    target_type: str
    target_id: str | None
    metadata: dict[str, Any]
    created_at: datetime


class AuditListResponse(BaseModel):
    items: list[AuditEventOut]


def _tenant_summary(
    row: dict[str, Any],
    *,
    members: int,
    documents_count: int,
    storage_bytes: int,
) -> TenantSummary:
    settings = row.get("settings") if isinstance(row.get("settings"), dict) else {}
    plan = resolve_plan(settings)
    return TenantSummary(
        id=row["id"],
        name=row["name"],
        slug=row["slug"],
        plan=plan,
        plan_label=str(PLANS[plan]["label"]),
        subscription_status=str(settings.get("subscription_status") or "active"),
        trial_ends_at=settings.get("trial_ends_at"),
        entitlements=entitlements_for(settings),
        usage=TenantUsage(
            members=members,
            documents=documents_count,
            storage_bytes=storage_bytes,
        ),
        created_at=row["created_at"],
        deleted_at=row.get("deleted_at"),
    )


async def _usage_maps(conn) -> tuple[dict, dict, dict]:  # noqa: ANN001
    member_rows = (
        await conn.execute(
            select(memberships.c.tenant_id, func.count())
            .where(memberships.c.status == "active")
            .group_by(memberships.c.tenant_id)
        )
    ).all()
    doc_rows = (
        await conn.execute(
            select(documents.c.tenant_id, func.count())
            .where(documents.c.deleted_at.is_(None))
            .group_by(documents.c.tenant_id)
        )
    ).all()
    storage_rows = (
        await conn.execute(
            select(attachments.c.tenant_id, func.coalesce(func.sum(attachments.c.size_bytes), 0))
            .where(attachments.c.deleted_at.is_(None))
            .group_by(attachments.c.tenant_id)
        )
    ).all()
    return (
        {row[0]: int(row[1] or 0) for row in member_rows},
        {row[0]: int(row[1] or 0) for row in doc_rows},
        {row[0]: int(row[1] or 0) for row in storage_rows},
    )


@router.get("/tenants", response_model=TenantListResponse)
async def list_tenants(
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> TenantListResponse:
    engine = get_engine(request)
    async with operator_transaction(engine, principal.user_id) as conn:
        rows = (
            (await conn.execute(select(tenants).order_by(tenants.c.created_at)))
            .mappings()
            .all()
        )
        member_map, doc_map, storage_map = await _usage_maps(conn)
    return TenantListResponse(
        items=[
            _tenant_summary(
                dict(row),
                members=member_map.get(row["id"], 0),
                documents_count=doc_map.get(row["id"], 0),
                storage_bytes=storage_map.get(row["id"], 0),
            )
            for row in rows
        ]
    )


@router.patch("/tenants/{tenant_id}", response_model=TenantSummary)
async def update_tenant(
    tenant_id: uuid.UUID,
    payload: TenantUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> TenantSummary:
    engine = get_engine(request)
    fields = payload.model_fields_set
    async with operator_transaction(engine, principal.user_id) as conn:
        row = (
            (await conn.execute(select(tenants).where(tenants.c.id == tenant_id)))
            .mappings()
            .first()
        )
        if row is None:
            raise ProblemException(404, "tenant-not-found", "Workspace not found")
        settings = dict(row.get("settings") or {})
        changes: dict[str, Any] = {}
        if "plan" in fields and payload.plan is not None:
            if payload.plan not in PLANS:
                raise ProblemException(422, "invalid-plan", "Unknown plan")
            settings["plan"] = payload.plan
            changes["plan"] = payload.plan
        if "subscription_status" in fields and payload.subscription_status is not None:
            if payload.subscription_status not in SUBSCRIPTION_STATUSES:
                raise ProblemException(422, "invalid-status", "Unknown subscription status")
            settings["subscription_status"] = payload.subscription_status
            changes["subscription_status"] = payload.subscription_status
        if "trial_ends_at" in fields:
            settings["trial_ends_at"] = payload.trial_ends_at
            changes["trial_ends_at"] = payload.trial_ends_at
        if "overrides" in fields and payload.overrides is not None:
            overrides = dict(settings.get("feature_overrides") or {})
            for key, value in payload.overrides.items():
                if key not in LIMIT_KEYS:
                    raise ProblemException(422, "invalid-override", f"Unknown override {key}")
                if value is None:
                    overrides.pop(key, None)
                elif value < 0:
                    raise ProblemException(422, "invalid-override", "Overrides must be >= 0")
                else:
                    overrides[key] = int(value)
            settings["feature_overrides"] = overrides
            changes["feature_overrides"] = overrides
        if changes:
            await conn.execute(
                update(tenants)
                .where(tenants.c.id == tenant_id)
                .values(settings=settings, updated_at=func.now())
            )
            await record_audit(
                conn,
                tenant_id=tenant_id,
                actor_user_id=principal.user_id,
                action="operator.tenant_updated",
                target_type="tenant",
                target_id=str(tenant_id),
                metadata={"changes": changes},
            )
        member_map, doc_map, storage_map = await _usage_maps(conn)
        refreshed = dict(row)
        refreshed["settings"] = settings
    return _tenant_summary(
        refreshed,
        members=member_map.get(tenant_id, 0),
        documents_count=doc_map.get(tenant_id, 0),
        storage_bytes=storage_map.get(tenant_id, 0),
    )


@router.get("/users", response_model=AdminUserListResponse)
async def list_users(
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> AdminUserListResponse:
    engine = get_engine(request)
    async with operator_transaction(engine, principal.user_id) as conn:
        rows = (
            (
                await conn.execute(
                    select(
                        users.c.id,
                        users.c.email,
                        users.c.display_name,
                        users.c.is_operator,
                        users.c.email_verified_at,
                        users.c.created_at,
                        users.c.deleted_at,
                    ).order_by(users.c.created_at)
                )
            )
            .mappings()
            .all()
        )
        counts = (
            await conn.execute(
                select(memberships.c.user_id, func.count())
                .where(memberships.c.status == "active")
                .group_by(memberships.c.user_id)
            )
        ).all()
    count_map = {row[0]: int(row[1] or 0) for row in counts}
    return AdminUserListResponse(
        items=[
            AdminUserOut(
                id=row["id"],
                email=row["email"],
                display_name=row["display_name"],
                is_operator=bool(row["is_operator"]),
                email_verified=row["email_verified_at"] is not None,
                workspaces=count_map.get(row["id"], 0),
                created_at=row["created_at"],
                deleted_at=row["deleted_at"],
            )
            for row in rows
        ]
    )


@router.patch("/users/{user_id}", response_model=AdminUserOut)
async def update_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> AdminUserOut:
    engine = get_engine(request)
    fields = payload.model_fields_set
    if fields and payload.disabled is None and payload.is_operator is None:
        raise ProblemException(422, "validation-error", "No changes provided")
    if user_id == principal.user_id and (
        ("disabled" in fields and payload.disabled is True)
        or ("is_operator" in fields and payload.is_operator is False)
    ):
        raise ProblemException(
            409, "cannot-modify-self", "Operators cannot disable or demote themselves"
        )
    async with operator_transaction(engine, principal.user_id) as conn:
        row = (
            (await conn.execute(select(users).where(users.c.id == user_id)))
            .mappings()
            .first()
        )
        if row is None:
            raise ProblemException(404, "user-not-found", "User not found")
        values: dict[str, Any] = {"updated_at": func.now()}
        changes: dict[str, Any] = {}
        if "disabled" in fields and payload.disabled is not None:
            values["deleted_at"] = func.now() if payload.disabled else None
            changes["disabled"] = payload.disabled
        if "is_operator" in fields and payload.is_operator is not None:
            values["is_operator"] = payload.is_operator
            changes["is_operator"] = payload.is_operator
        await conn.execute(update(users).where(users.c.id == user_id).values(**values))
        await record_audit(
            conn,
            tenant_id=None,
            actor_user_id=principal.user_id,
            action="operator.user_updated",
            target_type="user",
            target_id=str(user_id),
            metadata={"changes": changes},
        )
        refreshed = (
            (await conn.execute(select(users).where(users.c.id == user_id)))
            .mappings()
            .one()
        )
        workspaces = (
            await conn.execute(
                select(func.count())
                .select_from(memberships)
                .where(
                    memberships.c.user_id == user_id,
                    memberships.c.status == "active",
                )
            )
        ).scalar_one()
    return AdminUserOut(
        id=refreshed["id"],
        email=refreshed["email"],
        display_name=refreshed["display_name"],
        is_operator=bool(refreshed["is_operator"]),
        email_verified=refreshed["email_verified_at"] is not None,
        workspaces=int(workspaces or 0),
        created_at=refreshed["created_at"],
        deleted_at=refreshed["deleted_at"],
    )


@router.get("/audit", response_model=AuditListResponse)
async def list_audit(
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AuditListResponse:
    engine = get_engine(request)
    async with operator_transaction(engine, principal.user_id) as conn:
        rows = (
            (
                await conn.execute(
                    select(audit_events)
                    .order_by(audit_events.c.created_at.desc(), audit_events.c.id.desc())
                    .limit(limit)
                )
            )
            .mappings()
            .all()
        )
    return AuditListResponse(
        items=[
            AuditEventOut(
                id=row["id"],
                tenant_id=row["tenant_id"],
                actor_user_id=row["actor_user_id"],
                action=row["action"],
                target_type=row["target_type"],
                target_id=row["target_id"],
                metadata=dict(row.get("metadata") or {}),
                created_at=row["created_at"],
            )
            for row in rows
        ]
    )
