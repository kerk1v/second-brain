from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, insert, or_, select, update

from app.accounts.audit import record_audit
from app.auth.dependencies import get_engine, get_principal
from app.auth.principal import Principal
from app.billing.plans import (
    DEFAULT_PLAN,
    LIMIT_KEYS,
    PLAN_ID_RE,
    SUBSCRIPTION_STATUSES,
    billing_settings,
    default_billing,
    entitlements_for,
    get_user_billing,
    load_plan_catalog,
    normalize_billing_row,
    normalize_plan_row,
    resolve_plan,
    update_user_billing,
    user_owned_usage,
)
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import (
    attachments,
    audit_events,
    documents,
    memberships,
    plan_catalog,
    plan_grants,
    tenants,
    user_billing,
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
    owner_id: uuid.UUID | None = None
    owner_name: str | None = None
    owner_email: str | None = None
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
    reason: str | None = Field(default=None, max_length=500)
    subscription_status: str | None = None
    trial_ends_at: str | None = Field(default=None, max_length=40)
    overrides: dict[str, int | None] | None = None


class AdminUserUsage(BaseModel):
    members: int = 0
    documents: int = 0
    storage_bytes: int = 0


class AdminUserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    is_operator: bool
    email_verified: bool
    workspaces: int
    owned_workspaces: int = 0
    plan: str = DEFAULT_PLAN
    plan_label: str = "Free"
    plan_source: str | None = None
    subscription_status: str = "active"
    usage: AdminUserUsage = Field(default_factory=AdminUserUsage)
    entitlements: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    deleted_at: datetime | None = None


class AdminUserListResponse(BaseModel):
    items: list[AdminUserOut]
    total: int = 0
    limit: int = 10
    offset: int = 0


class AdminUserUpdate(BaseModel):
    disabled: bool | None = None
    is_operator: bool | None = None
    plan: str | None = Field(default=None, min_length=2, max_length=40)
    reason: str | None = Field(default=None, max_length=500)
    subscription_status: str | None = None
    trial_ends_at: str | None = Field(default=None, max_length=40)
    overrides: dict[str, int | None] | None = None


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


class PlanOut(BaseModel):
    id: str
    label: str
    description: str
    access_policy: str = "public"
    max_members: int
    max_documents: int
    storage_bytes: int
    monthly_price_usd: float
    yearly_price_usd: float
    trial_days: int
    is_active: bool
    position: int
    assigned_tenants: int = 0
    yearly_savings_percent: float | None = None


class PlanListResponse(BaseModel):
    items: list[PlanOut]


class PlanCreate(BaseModel):
    id: str = Field(min_length=2, max_length=40)
    label: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=400)
    max_members: int = Field(ge=0, le=1_000_000)
    max_documents: int = Field(ge=0, le=100_000_000)
    storage_bytes: int = Field(ge=0, le=10**15)
    monthly_price_usd: float = Field(default=0, ge=0, le=1_000_000)
    yearly_price_usd: float = Field(default=0, ge=0, le=1_000_000)
    trial_days: int = Field(default=0, ge=0, le=3650)
    is_active: bool = True
    position: int = Field(default=0, ge=0, le=10_000)
    access_policy: str = Field(default="public", pattern="^(public|admin_only|granted)$")


class PlanUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=400)
    max_members: int | None = Field(default=None, ge=0, le=1_000_000)
    max_documents: int | None = Field(default=None, ge=0, le=100_000_000)
    storage_bytes: int | None = Field(default=None, ge=0, le=10**15)
    monthly_price_usd: float | None = Field(default=None, ge=0, le=1_000_000)
    yearly_price_usd: float | None = Field(default=None, ge=0, le=1_000_000)
    trial_days: int | None = Field(default=None, ge=0, le=3650)
    is_active: bool | None = None
    position: int | None = Field(default=None, ge=0, le=10_000)
    access_policy: str | None = Field(
        default=None, pattern="^(public|admin_only|granted)$"
    )


class PlanGrantOut(BaseModel):
    id: uuid.UUID
    plan_id: str
    user_id: uuid.UUID
    email: str
    display_name: str
    granted_by: uuid.UUID
    reason: str
    created_at: datetime
    revoked_at: datetime | None = None
    expires_at: datetime | None = None
    active: bool = True


class PlanGrantListResponse(BaseModel):
    items: list[PlanGrantOut]


class PlanGrantCreate(BaseModel):
    user_id: uuid.UUID | None = None
    email: str | None = Field(default=None, max_length=320)
    reason: str = Field(min_length=1, max_length=500)
    expires_at: datetime | None = None


def _yearly_savings(monthly: float, yearly: float) -> float | None:
    if monthly <= 0 or yearly <= 0:
        return None
    full = monthly * 12
    if full <= yearly:
        return 0.0
    return round((full - yearly) / full * 100, 1)


def _plan_out(plan: dict[str, Any], assigned: int = 0) -> PlanOut:
    monthly = float(plan["monthly_price_usd"])
    yearly = float(plan["yearly_price_usd"])
    return PlanOut(
        id=plan["id"],
        label=plan["label"],
        description=plan.get("description") or "",
        access_policy=str(plan.get("access_policy") or "public"),
        max_members=int(plan["max_members"]),
        max_documents=int(plan["max_documents"]),
        storage_bytes=int(plan["storage_bytes"]),
        monthly_price_usd=monthly,
        yearly_price_usd=yearly,
        trial_days=int(plan.get("trial_days") or 0),
        is_active=bool(plan.get("is_active", True)),
        position=int(plan.get("position") or 0),
        assigned_tenants=assigned,
        yearly_savings_percent=_yearly_savings(monthly, yearly),
    )


async def _billing_map(conn, user_ids: set[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:  # noqa: ANN001
    if not user_ids:
        return {}
    rows = (
        (await conn.execute(select(user_billing).where(user_billing.c.user_id.in_(user_ids))))
        .mappings()
        .all()
    )
    return {row["user_id"]: normalize_billing_row(row) for row in rows}


async def _plan_usage(conn, catalog: dict[str, dict[str, Any]]) -> dict[str, int]:  # noqa: ANN001
    """Count non-deleted workspaces per plan via their primary owner's plan."""
    tenant_rows = (
        await conn.execute(
            select(tenants.c.id).where(tenants.c.deleted_at.is_(None))
        )
    ).scalars().all()
    owners = await _owner_map(conn)
    owner_ids = {owners[tid]["user_id"] for tid in tenant_rows if tid in owners}
    billing = await _billing_map(conn, owner_ids)
    counts: dict[str, int] = {plan_id: 0 for plan_id in catalog}
    for tenant_id in tenant_rows:
        owner = owners.get(tenant_id)
        row = billing.get(owner["user_id"]) if owner else None
        plan_id = resolve_plan(billing_settings(row or default_billing()), catalog)
        counts[plan_id] = counts.get(plan_id, 0) + 1
    return counts


def _tenant_summary(
    row: dict[str, Any],
    *,
    members: int,
    documents_count: int,
    storage_bytes: int,
    catalog: dict[str, dict[str, Any]],
    owner: dict[str, Any] | None = None,
    billing: dict[str, Any] | None = None,
) -> TenantSummary:
    billing_row = billing or default_billing()
    plan_settings = billing_settings(billing_row)
    plan = resolve_plan(plan_settings, catalog)
    entitlements = entitlements_for(plan_settings, catalog)
    owner_name = None
    owner_email = None
    owner_id = None
    if owner is not None:
        owner_id = owner.get("user_id")
        owner_email = owner.get("email")
        owner_name = (owner.get("display_name") or "").strip() or owner_email
    return TenantSummary(
        id=row["id"],
        name=row["name"],
        slug=row["slug"],
        owner_id=owner_id,
        owner_name=owner_name,
        owner_email=owner_email,
        plan=plan,
        plan_label=str(entitlements.get("label") or plan),
        subscription_status=str(billing_row.get("subscription_status") or "active"),
        trial_ends_at=billing_row.get("trial_ends_at"),
        entitlements=entitlements,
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


async def _owner_map(conn) -> dict:  # noqa: ANN001
    """Primary (earliest) active owner per workspace for the operator console."""
    rows = (
        await conn.execute(
            select(
                memberships.c.tenant_id,
                memberships.c.created_at,
                users.c.id,
                users.c.email,
                users.c.display_name,
            )
            .select_from(memberships.join(users, users.c.id == memberships.c.user_id))
            .where(
                memberships.c.role == "owner",
                memberships.c.status == "active",
                users.c.deleted_at.is_(None),
            )
            .order_by(memberships.c.created_at, users.c.id)
        )
    ).all()
    owners: dict = {}
    for row in rows:
        owners.setdefault(
            row.tenant_id,
            {
                "user_id": row.id,
                "email": row.email,
                "display_name": row.display_name,
            },
        )
    return owners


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
        owner_map = await _owner_map(conn)
        owner_ids = {owner_map[row["id"]]["user_id"] for row in rows if row["id"] in owner_map}
        billing_map = await _billing_map(conn, owner_ids)
        catalog = await load_plan_catalog(conn)
    return TenantListResponse(
        items=[
            _tenant_summary(
                dict(row),
                members=member_map.get(row["id"], 0),
                documents_count=doc_map.get(row["id"], 0),
                storage_bytes=storage_map.get(row["id"], 0),
                catalog=catalog,
                owner=owner_map.get(row["id"]),
                billing=(
                    billing_map.get(owner_map[row["id"]]["user_id"])
                    if row["id"] in owner_map
                    else None
                ),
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
        owners = await _owner_map(conn)
        owner = owners.get(tenant_id)
        changes: dict[str, Any] = {}
        billing_updates: dict[str, Any] = {}
        assigned_plan: str | None = None
        if "plan" in fields and payload.plan is not None:
            catalog = await load_plan_catalog(conn)
            if payload.plan not in catalog:
                raise ProblemException(422, "invalid-plan", "Unknown plan")
            billing_updates["plan"] = payload.plan
            billing_updates["plan_source"] = "operator"
            changes["plan"] = payload.plan
            assigned_plan = payload.plan
        if "subscription_status" in fields and payload.subscription_status is not None:
            if payload.subscription_status not in SUBSCRIPTION_STATUSES:
                raise ProblemException(422, "invalid-status", "Unknown subscription status")
            billing_updates["subscription_status"] = payload.subscription_status
            changes["subscription_status"] = payload.subscription_status
        if "trial_ends_at" in fields:
            billing_updates["trial_ends_at"] = payload.trial_ends_at
            changes["trial_ends_at"] = payload.trial_ends_at
        if "overrides" in fields and payload.overrides is not None:
            current_billing = (
                await get_user_billing(conn, owner["user_id"])
                if owner is not None
                else default_billing()
            )
            overrides = dict(current_billing.get("feature_overrides") or {})
            for key, value in payload.overrides.items():
                if key not in LIMIT_KEYS:
                    raise ProblemException(422, "invalid-override", f"Unknown override {key}")
                if value is None:
                    overrides.pop(key, None)
                elif value < 0:
                    raise ProblemException(422, "invalid-override", "Overrides must be >= 0")
                else:
                    overrides[key] = int(value)
            billing_updates["feature_overrides"] = overrides
            changes["feature_overrides"] = overrides
        if billing_updates:
            if owner is None:
                raise ProblemException(
                    409,
                    "workspace-owner-required",
                    "This workspace has no owner to assign a plan to",
                )
            updated_billing = await update_user_billing(
                conn, owner["user_id"], billing_updates
            )
            await record_audit(
                conn,
                tenant_id=tenant_id,
                actor_user_id=principal.user_id,
                action="operator.tenant_updated",
                target_type="tenant",
                target_id=str(tenant_id),
                metadata={
                    "changes": changes,
                    "owner_id": str(owner["user_id"]),
                },
            )
            if assigned_plan is not None:
                await record_audit(
                    conn,
                    tenant_id=tenant_id,
                    actor_user_id=principal.user_id,
                    action="operator.plan_assigned",
                    target_type="user",
                    target_id=str(owner["user_id"]),
                    metadata={
                        "plan": assigned_plan,
                        "reason": payload.reason,
                        "workspace_id": str(tenant_id),
                        "owner_email": owner.get("email"),
                    },
                )
        else:
            updated_billing = (
                await get_user_billing(conn, owner["user_id"])
                if owner is not None
                else default_billing()
            )
        member_map, doc_map, storage_map = await _usage_maps(conn)
        catalog = await load_plan_catalog(conn)
        refreshed = dict(row)
    return _tenant_summary(
        refreshed,
        members=member_map.get(tenant_id, 0),
        documents_count=doc_map.get(tenant_id, 0),
        storage_bytes=storage_map.get(tenant_id, 0),
        catalog=catalog,
        owner=owner,
        billing=updated_billing,
    )


def _admin_user_out(
    row: dict[str, Any],
    *,
    workspaces: int,
    billing: dict[str, Any] | None,
    catalog: dict[str, dict[str, Any]],
    usage: dict[str, Any] | None,
) -> AdminUserOut:
    billing_row = billing or default_billing(row.get("id"))
    plan_settings = billing_settings(billing_row)
    plan = resolve_plan(plan_settings, catalog)
    entitlements = entitlements_for(plan_settings, catalog)
    usage_row = usage or {}
    return AdminUserOut(
        id=row["id"],
        email=row["email"],
        display_name=row["display_name"],
        is_operator=bool(row["is_operator"]),
        email_verified=row.get("email_verified_at") is not None,
        workspaces=workspaces,
        owned_workspaces=int(usage_row.get("workspaces") or 0),
        plan=plan,
        plan_label=str(entitlements.get("label") or plan),
        plan_source=billing_row.get("plan_source"),
        subscription_status=str(billing_row.get("subscription_status") or "active"),
        usage=AdminUserUsage(
            members=int(usage_row.get("members") or 0),
            documents=int(usage_row.get("documents") or 0),
            storage_bytes=int(usage_row.get("storage_bytes") or 0),
        ),
        entitlements=entitlements,
        created_at=row["created_at"],
        deleted_at=row.get("deleted_at"),
    )


@router.get("/users", response_model=AdminUserListResponse)
async def list_users(
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
    q: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AdminUserListResponse:
    engine = get_engine(request)
    search = (q or "").strip().lower()
    filters = []
    if search:
        pattern = f"%{search}%"
        filters.append(
            or_(
                func.lower(users.c.email).like(pattern),
                func.lower(users.c.display_name).like(pattern),
            )
        )
    async with operator_transaction(engine, principal.user_id) as conn:
        total = int(
            (
                await conn.execute(
                    select(func.count()).select_from(users).where(*filters)
                )
            ).scalar_one()
            or 0
        )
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
                    )
                    .where(*filters)
                    .order_by(users.c.created_at, users.c.id)
                    .limit(limit)
                    .offset(offset)
                )
            )
            .mappings()
            .all()
        )
        user_ids = [row["id"] for row in rows]
        counts = []
        if user_ids:
            counts = (
                await conn.execute(
                    select(memberships.c.user_id, func.count())
                    .where(
                        memberships.c.status == "active",
                        memberships.c.user_id.in_(user_ids),
                    )
                    .group_by(memberships.c.user_id)
                )
            ).all()
        count_map = {row[0]: int(row[1] or 0) for row in counts}
        billing_map = await _billing_map(conn, set(user_ids))
        catalog = await load_plan_catalog(conn)
        usage_map: dict[uuid.UUID, dict[str, Any]] = {}
        for uid in user_ids:
            usage_map[uid] = await user_owned_usage(conn, uid)
    return AdminUserListResponse(
        items=[
            _admin_user_out(
                dict(row),
                workspaces=count_map.get(row["id"], 0),
                billing=billing_map.get(row["id"]),
                catalog=catalog,
                usage=usage_map.get(row["id"]),
            )
            for row in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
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
    has_account = ("disabled" in fields and payload.disabled is not None) or (
        "is_operator" in fields and payload.is_operator is not None
    )
    has_billing = (
        ("plan" in fields and payload.plan is not None)
        or ("subscription_status" in fields and payload.subscription_status is not None)
        or ("trial_ends_at" in fields)
        or ("overrides" in fields and payload.overrides is not None)
    )
    if not has_account and not has_billing:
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
        values: dict[str, Any] = {}
        changes: dict[str, Any] = {}
        if "disabled" in fields and payload.disabled is not None:
            values["deleted_at"] = func.now() if payload.disabled else None
            changes["disabled"] = payload.disabled
        if "is_operator" in fields and payload.is_operator is not None:
            values["is_operator"] = payload.is_operator
            changes["is_operator"] = payload.is_operator
        if values:
            values["updated_at"] = func.now()
            await conn.execute(update(users).where(users.c.id == user_id).values(**values))
        billing_updates: dict[str, Any] = {}
        billing_changes: dict[str, Any] = {}
        assigned_plan: str | None = None
        if "plan" in fields and payload.plan is not None:
            catalog = await load_plan_catalog(conn)
            if payload.plan not in catalog:
                raise ProblemException(422, "invalid-plan", "Unknown plan")
            billing_updates["plan"] = payload.plan
            billing_updates["plan_source"] = "operator"
            billing_changes["plan"] = payload.plan
            assigned_plan = payload.plan
        if "subscription_status" in fields and payload.subscription_status is not None:
            if payload.subscription_status not in SUBSCRIPTION_STATUSES:
                raise ProblemException(422, "invalid-status", "Unknown subscription status")
            billing_updates["subscription_status"] = payload.subscription_status
            billing_changes["subscription_status"] = payload.subscription_status
        if "trial_ends_at" in fields:
            billing_updates["trial_ends_at"] = payload.trial_ends_at
            billing_changes["trial_ends_at"] = payload.trial_ends_at
        if "overrides" in fields and payload.overrides is not None:
            current_billing = await get_user_billing(conn, user_id)
            overrides = dict(current_billing.get("feature_overrides") or {})
            for key, value in payload.overrides.items():
                if key not in LIMIT_KEYS:
                    raise ProblemException(422, "invalid-override", f"Unknown override {key}")
                if value is None:
                    overrides.pop(key, None)
                elif value < 0:
                    raise ProblemException(422, "invalid-override", "Overrides must be >= 0")
                else:
                    overrides[key] = int(value)
            billing_updates["feature_overrides"] = overrides
            billing_changes["feature_overrides"] = overrides
        if billing_updates:
            await update_user_billing(conn, user_id, billing_updates)
        if changes or billing_changes:
            await record_audit(
                conn,
                tenant_id=None,
                actor_user_id=principal.user_id,
                action="operator.user_updated",
                target_type="user",
                target_id=str(user_id),
                metadata={"changes": {**changes, **billing_changes}},
            )
        if assigned_plan is not None:
            await record_audit(
                conn,
                tenant_id=None,
                actor_user_id=principal.user_id,
                action="operator.plan_assigned",
                target_type="user",
                target_id=str(user_id),
                metadata={
                    "plan": assigned_plan,
                    "reason": payload.reason,
                    "email": row["email"],
                },
            )
        refreshed = (
            (await conn.execute(select(users).where(users.c.id == user_id)))
            .mappings()
            .one()
        )
        workspaces = int(
            (
                await conn.execute(
                    select(func.count())
                    .select_from(memberships)
                    .where(
                        memberships.c.user_id == user_id,
                        memberships.c.status == "active",
                    )
                )
            ).scalar_one()
            or 0
        )
        billing = await get_user_billing(conn, user_id)
        catalog = await load_plan_catalog(conn)
        usage = await user_owned_usage(conn, user_id)
    return _admin_user_out(
        dict(refreshed),
        workspaces=workspaces,
        billing=billing,
        catalog=catalog,
        usage=usage,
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


@router.get("/plans", response_model=PlanListResponse)
async def list_plans(
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> PlanListResponse:
    engine = get_engine(request)
    async with operator_transaction(engine, principal.user_id) as conn:
        catalog = await load_plan_catalog(conn)
        usage = await _plan_usage(conn, catalog)
    ordered = sorted(catalog.values(), key=lambda plan: (plan.get("position", 0), plan["id"]))
    return PlanListResponse(items=[_plan_out(plan, usage.get(plan["id"], 0)) for plan in ordered])


@router.post("/plans", response_model=PlanOut, status_code=201)
async def create_plan(
    payload: PlanCreate,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> PlanOut:
    engine = get_engine(request)
    plan_id = payload.id.strip().lower()
    if not PLAN_ID_RE.match(plan_id):
        raise ProblemException(
            422,
            "invalid-plan-id",
            "Plan id must use 2–40 lowercase letters, digits or hyphens",
        )
    async with operator_transaction(engine, principal.user_id) as conn:
        existing = (
            await conn.execute(select(plan_catalog.c.id).where(plan_catalog.c.id == plan_id))
        ).first()
        if existing is not None:
            raise ProblemException(409, "plan-exists", "A plan with this id already exists")
        row = (
            (
                await conn.execute(
                    insert(plan_catalog)
                    .values(
                        id=plan_id,
                        label=payload.label.strip(),
                        description=payload.description.strip(),
                        max_members=payload.max_members,
                        max_documents=payload.max_documents,
                        storage_bytes=payload.storage_bytes,
                        monthly_price_usd=payload.monthly_price_usd,
                        yearly_price_usd=payload.yearly_price_usd,
                        trial_days=payload.trial_days,
                        is_active=payload.is_active,
                        position=payload.position,
                        access_policy=payload.access_policy,
                    )
                    .returning(plan_catalog)
                )
            )
            .mappings()
            .one()
        )
        await record_audit(
            conn,
            actor_user_id=principal.user_id,
            action="operator.plan_created",
            target_type="plan",
            target_id=plan_id,
            metadata={
                "label": payload.label.strip(),
                "monthly_price_usd": payload.monthly_price_usd,
                "yearly_price_usd": payload.yearly_price_usd,
                "access_policy": payload.access_policy,
            },
        )
    return _plan_out(normalize_plan_row(row))


@router.patch("/plans/{plan_id}", response_model=PlanOut)
async def update_plan(
    plan_id: str,
    payload: PlanUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> PlanOut:
    engine = get_engine(request)
    fields = payload.model_fields_set
    if not fields:
        raise ProblemException(422, "validation-error", "No changes provided")
    async with operator_transaction(engine, principal.user_id) as conn:
        current = (
            (await conn.execute(select(plan_catalog).where(plan_catalog.c.id == plan_id)))
            .mappings()
            .first()
        )
        if current is None:
            raise ProblemException(404, "plan-not-found", "Plan not found")
        values: dict[str, Any] = {"updated_at": func.now()}
        changes: dict[str, Any] = {}
        for key in (
            "label",
            "description",
            "max_members",
            "max_documents",
            "storage_bytes",
            "monthly_price_usd",
            "yearly_price_usd",
            "trial_days",
            "is_active",
            "position",
            "access_policy",
        ):
            if key not in fields:
                continue
            value = getattr(payload, key)
            if value is None:
                continue
            if key in ("label", "description"):
                value = value.strip()
                if key == "label" and not value:
                    raise ProblemException(422, "validation-error", "Label cannot be empty")
            if key == "is_active" and value is False and plan_id == DEFAULT_PLAN:
                raise ProblemException(
                    409,
                    "default-plan-locked",
                    "The fallback plan must stay active",
                )
            if key == "access_policy" and plan_id == DEFAULT_PLAN and value != "public":
                raise ProblemException(
                    409,
                    "default-plan-locked",
                    "The fallback plan must stay public",
                )
            values[key] = value
            changes[key] = value
        if not changes:
            raise ProblemException(422, "validation-error", "No changes provided")
        row = (
            (
                await conn.execute(
                    update(plan_catalog)
                    .where(plan_catalog.c.id == plan_id)
                    .values(**values)
                    .returning(plan_catalog)
                )
            )
            .mappings()
            .one()
        )
        catalog = await load_plan_catalog(conn)
        usage = await _plan_usage(conn, catalog)
        await record_audit(
            conn,
            actor_user_id=principal.user_id,
            action="operator.plan_updated",
            target_type="plan",
            target_id=plan_id,
            metadata={"changes": changes},
        )
    return _plan_out(normalize_plan_row(row), usage.get(plan_id, 0))


@router.delete("/plans/{plan_id}", status_code=204)
async def delete_plan(
    plan_id: str,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> Response:
    engine = get_engine(request)
    if plan_id == DEFAULT_PLAN:
        raise ProblemException(
            409, "default-plan-locked", "The fallback plan cannot be deleted"
        )
    async with operator_transaction(engine, principal.user_id) as conn:
        row = (
            await conn.execute(select(plan_catalog.c.id).where(plan_catalog.c.id == plan_id))
        ).first()
        if row is None:
            raise ProblemException(404, "plan-not-found", "Plan not found")
        catalog = await load_plan_catalog(conn)
        usage = await _plan_usage(conn, catalog)
        users_on_plan = int(
            (
                await conn.execute(
                    select(func.count())
                    .select_from(user_billing)
                    .where(user_billing.c.plan == plan_id)
                )
            ).scalar_one()
            or 0
        )
        if usage.get(plan_id, 0) > 0 or users_on_plan > 0:
            raise ProblemException(
                409,
                "plan-in-use",
                "Move workspaces and users to another plan before deleting this plan",
                assigned_tenants=usage.get(plan_id, 0),
            )
        await conn.execute(delete(plan_catalog).where(plan_catalog.c.id == plan_id))
        await record_audit(
            conn,
            actor_user_id=principal.user_id,
            action="operator.plan_deleted",
            target_type="plan",
            target_id=plan_id,
            metadata={},
        )
    return Response(status_code=204)


def _grant_out(row: Any) -> PlanGrantOut:
    active = row["revoked_at"] is None
    expires_at = row.get("expires_at")
    if active and expires_at is not None:
        active = expires_at > datetime.now(UTC)
    return PlanGrantOut(
        id=row["id"],
        plan_id=row["plan_id"],
        user_id=row["user_id"],
        email=row["email"],
        display_name=row.get("display_name") or "",
        granted_by=row["granted_by"],
        reason=row.get("reason") or "",
        created_at=row["created_at"],
        revoked_at=row.get("revoked_at"),
        expires_at=expires_at,
        active=active,
    )


async def _grant_rows(conn, plan_id: str, *, grant_id: uuid.UUID | None = None):  # noqa: ANN001
    stmt = (
        select(
            plan_grants.c.id,
            plan_grants.c.plan_id,
            plan_grants.c.user_id,
            plan_grants.c.granted_by,
            plan_grants.c.reason,
            plan_grants.c.created_at,
            plan_grants.c.revoked_at,
            plan_grants.c.expires_at,
            users.c.email,
            users.c.display_name,
        )
        .select_from(
            plan_grants.join(users, users.c.id == plan_grants.c.user_id)
        )
        .where(plan_grants.c.plan_id == plan_id)
        .order_by(plan_grants.c.created_at.desc())
    )
    if grant_id is not None:
        stmt = stmt.where(plan_grants.c.id == grant_id)
    return (await conn.execute(stmt)).mappings().all()


@router.get("/plans/{plan_id}/grants", response_model=PlanGrantListResponse)
async def list_plan_grants(
    plan_id: str,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> PlanGrantListResponse:
    engine = get_engine(request)
    async with operator_transaction(engine, principal.user_id) as conn:
        plan_exists = (
            await conn.execute(
                select(plan_catalog.c.id).where(plan_catalog.c.id == plan_id)
            )
        ).first()
        if plan_exists is None:
            raise ProblemException(404, "plan-not-found", "Plan not found")
        rows = await _grant_rows(conn, plan_id)
    return PlanGrantListResponse(items=[_grant_out(row) for row in rows])


@router.post("/plans/{plan_id}/grants", response_model=PlanGrantOut, status_code=201)
async def create_plan_grant(
    plan_id: str,
    payload: PlanGrantCreate,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> PlanGrantOut:
    engine = get_engine(request)
    reason = payload.reason.strip()
    if not reason:
        raise ProblemException(422, "validation-error", "A reason is required")
    if payload.user_id is None and not (payload.email and payload.email.strip()):
        raise ProblemException(422, "validation-error", "Specify a user id or email")
    async with operator_transaction(engine, principal.user_id) as conn:
        plan_exists = (
            await conn.execute(
                select(plan_catalog.c.id).where(plan_catalog.c.id == plan_id)
            )
        ).first()
        if plan_exists is None:
            raise ProblemException(404, "plan-not-found", "Plan not found")
        if payload.user_id is not None:
            user_row = (
                (
                    await conn.execute(
                        select(users.c.id, users.c.email).where(
                            users.c.id == payload.user_id,
                            users.c.deleted_at.is_(None),
                        )
                    )
                )
                .mappings()
                .first()
            )
        else:
            email = payload.email.strip().lower()
            user_row = (
                (
                    await conn.execute(
                        select(users.c.id, users.c.email).where(
                            func.lower(users.c.email) == email,
                            users.c.deleted_at.is_(None),
                        )
                    )
                )
                .mappings()
                .first()
            )
        if user_row is None:
            raise ProblemException(404, "user-not-found", "User not found")
        user_id = user_row["id"]
        # Expired active grants no longer block a fresh designation.
        await conn.execute(
            update(plan_grants)
            .where(
                plan_grants.c.plan_id == plan_id,
                plan_grants.c.user_id == user_id,
                plan_grants.c.revoked_at.is_(None),
                plan_grants.c.expires_at.is_not(None),
                plan_grants.c.expires_at <= func.now(),
            )
            .values(revoked_at=func.now())
        )
        existing = (
            await conn.execute(
                select(plan_grants.c.id).where(
                    plan_grants.c.plan_id == plan_id,
                    plan_grants.c.user_id == user_id,
                    plan_grants.c.revoked_at.is_(None),
                )
            )
        ).first()
        if existing is not None:
            raise ProblemException(
                409,
                "grant-exists",
                "This user already has an active grant for this plan",
            )
        grant_id = new_uuid7()
        await conn.execute(
            insert(plan_grants).values(
                id=grant_id,
                plan_id=plan_id,
                user_id=user_id,
                granted_by=principal.user_id,
                reason=reason,
                expires_at=payload.expires_at,
            )
        )
        await record_audit(
            conn,
            actor_user_id=principal.user_id,
            action="operator.plan_grant_created",
            target_type="plan",
            target_id=plan_id,
            metadata={
                "grant_id": str(grant_id),
                "user_id": str(user_id),
                "email": user_row["email"],
                "reason": reason,
                "expires_at": payload.expires_at.isoformat()
                if payload.expires_at is not None
                else None,
            },
        )
        rows = await _grant_rows(conn, plan_id, grant_id=grant_id)
    return _grant_out(rows[0])


@router.delete("/plans/{plan_id}/grants/{grant_id}", status_code=204)
async def revoke_plan_grant(
    plan_id: str,
    grant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> Response:
    engine = get_engine(request)
    async with operator_transaction(engine, principal.user_id) as conn:
        row = (
            await conn.execute(
                select(plan_grants.c.id, plan_grants.c.user_id).where(
                    plan_grants.c.id == grant_id,
                    plan_grants.c.plan_id == plan_id,
                    plan_grants.c.revoked_at.is_(None),
                )
            )
        ).mappings().first()
        if row is None:
            raise ProblemException(404, "grant-not-found", "Grant not found")
        await conn.execute(
            update(plan_grants)
            .where(plan_grants.c.id == grant_id)
            .values(revoked_at=func.now())
        )
        await record_audit(
            conn,
            actor_user_id=principal.user_id,
            action="operator.plan_grant_revoked",
            target_type="plan",
            target_id=plan_id,
            metadata={"grant_id": str(grant_id), "user_id": str(row["user_id"])},
        )
    return Response(status_code=204)
