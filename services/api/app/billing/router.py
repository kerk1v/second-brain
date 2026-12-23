from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.accounts.audit import record_audit
from app.auth.dependencies import authorize_workspace, get_engine, get_principal, get_settings
from app.auth.principal import Principal
from app.billing.plans import (
    active_grant_plan_ids,
    billing_settings,
    default_billing,
    entitlements_for,
    get_user_billing,
    has_active_grant,
    load_plan_catalog,
    normalize_plan_row,
    owned_usage_for_tenant,
    plan_access_policy,
    resolve_plan,
    update_user_billing,
    user_owned_usage,
    workspace_owner,
)
from app.billing.stripe_client import (
    create_checkout_session,
    create_portal_session,
)
from app.billing.stripe_webhook import parse_event, process_webhook_event
from app.errors import ProblemException
from app.models import tenants
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1", tags=["billing"])


class PlanPublic(BaseModel):
    id: str
    label: str
    description: str
    max_members: int
    max_documents: int
    storage_bytes: int
    monthly_price_usd: float
    yearly_price_usd: float
    trial_days: int
    yearly_savings_percent: float | None = None
    access_policy: str = "public"
    eligible: bool = True


class PlanPublicList(BaseModel):
    currency: str = "USD"
    items: list[PlanPublic]


class BillingUsageOut(BaseModel):
    members: int = 0
    pending_invitations: int = 0
    documents: int = 0
    storage_bytes: int = 0


class BillingStatusOut(BaseModel):
    plan: str
    plan_label: str
    access_policy: str = "public"
    plan_source: str | None = None
    owner_id: uuid.UUID | None = None
    owner_name: str | None = None
    owner_email: str | None = None
    owned_workspaces: int = 0
    usage: BillingUsageOut = BillingUsageOut()
    subscription_status: str
    billing_interval: str | None = None
    trial_ends_at: str | None = None
    current_period_end: datetime | None = None
    trial_used: bool = False
    has_stripe_customer: bool = False
    has_stripe_subscription: bool = False
    billing_configured: bool = False
    monthly_price_usd: float = 0.0
    yearly_price_usd: float = 0.0
    max_members: int = 0
    max_documents: int = 0
    storage_bytes: int = 0
    can_manage: bool = False
    can_add_members: bool = False


class CheckoutRequest(BaseModel):
    plan: str = Field(min_length=2, max_length=40)
    interval: str = Field(pattern="^(month|year)$")


class CheckoutResponse(BaseModel):
    url: str


class ActivateRequest(BaseModel):
    plan: str = Field(min_length=2, max_length=40)


class ActivateResponse(BaseModel):
    plan: str
    status: str = "active"


class PortalResponse(BaseModel):
    url: str


def _savings(monthly: float, yearly: float) -> float | None:
    if monthly <= 0 or yearly <= 0:
        return None
    full = monthly * 12
    if full <= yearly:
        return 0.0
    return round((full - yearly) / full * 100, 1)


def _plan_public(plan: dict[str, Any], *, eligible: bool = True) -> PlanPublic:
    monthly = float(plan["monthly_price_usd"])
    yearly = float(plan["yearly_price_usd"])
    return PlanPublic(
        id=plan["id"],
        label=plan["label"],
        description=plan.get("description") or "",
        max_members=int(plan["max_members"]),
        max_documents=int(plan["max_documents"]),
        storage_bytes=int(plan["storage_bytes"]),
        monthly_price_usd=monthly,
        yearly_price_usd=yearly,
        trial_days=int(plan.get("trial_days") or 0),
        yearly_savings_percent=_savings(monthly, yearly),
        access_policy=plan_access_policy(plan),
        eligible=eligible,
    )


@router.get("/billing/plans", response_model=PlanPublicList)
async def list_public_plans(
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> PlanPublicList:
    engine = get_engine(request)
    async with engine.connect() as conn:
        catalog = await load_plan_catalog(conn)
        granted = await active_grant_plan_ids(conn, principal.user_id)
    visible: list[dict[str, Any]] = []
    for plan in catalog.values():
        if not plan.get("is_active", True):
            continue
        policy = plan_access_policy(plan)
        if policy == "admin_only":
            continue
        if policy == "granted" and plan["id"] not in granted:
            continue
        visible.append(plan)
    plans = sorted(
        visible,
        key=lambda plan: (int(plan.get("position") or 0), plan["id"]),
    )
    return PlanPublicList(items=[_plan_public(plan) for plan in plans])


async def _tenant_row(conn, tenant_id: uuid.UUID):  # noqa: ANN001
    row = (
        (await conn.execute(select(tenants).where(tenants.c.id == tenant_id)))
        .mappings()
        .first()
    )
    if row is None:
        raise ProblemException(404, "workspace-not-found", "Workspace not found")
    return row


def _require_owner(owner: dict[str, Any] | None, principal: Principal) -> dict[str, Any]:
    if owner is None:
        raise ProblemException(
            409,
            "workspace-owner-required",
            "This workspace has no owner to assign a plan to",
        )
    if principal.user_id != owner["user_id"]:
        raise ProblemException(
            403,
            "workspace-owner-required",
            "Only the workspace owner can change the plan",
        )
    return owner


@router.get("/workspaces/{tenant_id}/billing", response_model=BillingStatusOut)
async def get_billing_status(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> BillingStatusOut:
    engine = get_engine(request)
    settings = get_settings(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        await _tenant_row(conn, tenant_id)
        owner = await workspace_owner(conn, tenant_id)
        catalog = await load_plan_catalog(conn)
        if owner is not None:
            billing = await get_user_billing(conn, owner["user_id"])
            usage = await user_owned_usage(conn, owner["user_id"])
        else:
            billing = default_billing()
            usage = await owned_usage_for_tenant(conn, tenant_id)
    plan_settings = billing_settings(billing)
    plan_id = resolve_plan(plan_settings, catalog)
    entitlements = entitlements_for(plan_settings, catalog)
    return BillingStatusOut(
        plan=plan_id,
        plan_label=str(entitlements.get("label") or plan_id),
        access_policy=plan_access_policy(catalog.get(plan_id)),
        plan_source=billing.get("plan_source"),
        owner_id=owner["user_id"] if owner else None,
        owner_name=(owner.get("display_name") or owner.get("email")) if owner else None,
        owner_email=owner.get("email") if owner else None,
        owned_workspaces=int(usage.get("workspaces") or 0),
        usage=BillingUsageOut(
            members=int(usage.get("members") or 0),
            pending_invitations=int(usage.get("pending_invitations") or 0),
            documents=int(usage.get("documents") or 0),
            storage_bytes=int(usage.get("storage_bytes") or 0),
        ),
        subscription_status=str(billing.get("subscription_status") or "active"),
        billing_interval=billing.get("billing_interval"),
        trial_ends_at=billing.get("trial_ends_at"),
        current_period_end=billing.get("current_period_end"),
        trial_used=bool(billing.get("trial_used")),
        has_stripe_customer=bool(billing.get("stripe_customer_id")),
        has_stripe_subscription=bool(billing.get("stripe_subscription_id")),
        billing_configured=bool(settings.stripe_secret_key),
        monthly_price_usd=float(entitlements.get("monthly_price_usd") or 0),
        yearly_price_usd=float(entitlements.get("yearly_price_usd") or 0),
        max_members=int(entitlements.get("max_members") or 0),
        max_documents=int(entitlements.get("max_documents") or 0),
        storage_bytes=int(entitlements.get("storage_bytes") or 0),
        can_manage=bool(owner is not None and principal.user_id == owner["user_id"]),
        can_add_members=(
            int(usage.get("members") or 0)
            + int(usage.get("pending_invitations") or 0)
            < int(entitlements.get("max_members") or 0)
        ),
    )


@router.post("/workspaces/{tenant_id}/billing/checkout", response_model=CheckoutResponse)
async def create_checkout(
    tenant_id: uuid.UUID,
    payload: CheckoutRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> CheckoutResponse:
    engine = get_engine(request)
    settings = get_settings(request)
    await authorize_workspace(engine, principal, tenant_id, "admin")
    transport = getattr(request.app.state, "stripe_transport", None)
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        await _tenant_row(conn, tenant_id)
        owner = _require_owner(await workspace_owner(conn, tenant_id), principal)
        billing = await get_user_billing(conn, owner["user_id"])
        catalog = await load_plan_catalog(conn)
        plan = catalog.get(payload.plan)
        if plan is None or not plan.get("is_active", True):
            raise ProblemException(422, "invalid-plan", "Unknown or inactive plan")
        policy = plan_access_policy(plan)
        if policy == "admin_only":
            raise ProblemException(
                403,
                "plan-admin-only",
                "This plan is assigned by an operator",
            )
        if policy == "granted" and not await has_active_grant(
            conn, plan["id"], owner["user_id"]
        ):
            raise ProblemException(
                403,
                "plan-grant-required",
                "This plan requires an invitation from an operator",
            )
        amount = (
            float(plan["yearly_price_usd"])
            if payload.interval == "year"
            else float(plan["monthly_price_usd"])
        )
        if amount <= 0:
            raise ProblemException(
                422, "plan-not-purchasable", "This plan does not require a subscription"
            )
        apply_trial = (
            int(plan.get("trial_days") or 0) > 0
            and not billing.get("stripe_subscription_id")
            and not billing.get("trial_used")
        )
        customer_id = billing.get("stripe_customer_id")
        owner_id = owner["user_id"]
        owner_email = owner["email"]
    session = await create_checkout_session(
        settings,
        user_id=str(owner_id),
        tenant_id=str(tenant_id),
        email=owner_email,
        plan=normalize_plan_row(plan),
        interval=payload.interval,
        customer_id=customer_id,
        apply_trial=apply_trial,
        transport=transport,
    )
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        await record_audit(
            conn,
            tenant_id=tenant_id,
            actor_user_id=principal.user_id,
            action="billing.checkout_started",
            target_type="user",
            target_id=str(owner_id),
            metadata={
                "plan": payload.plan,
                "interval": payload.interval,
                "workspace_id": str(tenant_id),
            },
        )
    return CheckoutResponse(url=session["url"])


@router.post("/workspaces/{tenant_id}/billing/activate", response_model=ActivateResponse)
async def activate_plan(
    tenant_id: uuid.UUID,
    payload: ActivateRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> ActivateResponse:
    """Activate a zero-price plan the owner is eligible for without Stripe."""
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "admin")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        await _tenant_row(conn, tenant_id)
        owner = _require_owner(await workspace_owner(conn, tenant_id), principal)
        catalog = await load_plan_catalog(conn)
        plan = catalog.get(payload.plan)
        if plan is None or not plan.get("is_active", True):
            raise ProblemException(422, "invalid-plan", "Unknown or inactive plan")
        policy = plan_access_policy(plan)
        if policy == "admin_only":
            raise ProblemException(
                403, "plan-admin-only", "This plan is assigned by an operator"
            )
        if policy == "granted" and not await has_active_grant(
            conn, plan["id"], owner["user_id"]
        ):
            raise ProblemException(
                403,
                "plan-grant-required",
                "This plan requires an invitation from an operator",
            )
        if (
            float(plan["monthly_price_usd"]) > 0
            or float(plan["yearly_price_usd"]) > 0
        ):
            raise ProblemException(
                422,
                "plan-requires-checkout",
                "This plan requires Stripe Checkout",
            )
        await update_user_billing(
            conn,
            owner["user_id"],
            {
                "plan": payload.plan,
                "subscription_status": "active",
                "plan_source": "self_service",
            },
        )
        await record_audit(
            conn,
            tenant_id=tenant_id,
            actor_user_id=principal.user_id,
            action="billing.plan_activated",
            target_type="user",
            target_id=str(owner["user_id"]),
            metadata={
                "plan": payload.plan,
                "access_policy": policy,
                "workspace_id": str(tenant_id),
            },
        )
    return ActivateResponse(plan=payload.plan)


@router.post("/workspaces/{tenant_id}/billing/portal", response_model=PortalResponse)
async def create_portal(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> PortalResponse:
    engine = get_engine(request)
    settings = get_settings(request)
    await authorize_workspace(engine, principal, tenant_id, "admin")
    transport = getattr(request.app.state, "stripe_transport", None)
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        await _tenant_row(conn, tenant_id)
        owner = _require_owner(await workspace_owner(conn, tenant_id), principal)
        billing = await get_user_billing(conn, owner["user_id"])
        customer_id = billing.get("stripe_customer_id")
    if not customer_id:
        raise ProblemException(
            409,
            "no-billing-customer",
            "This workspace has no subscription to manage yet",
        )
    session = await create_portal_session(
        settings,
        customer_id=customer_id,
        tenant_id=str(tenant_id),
        transport=transport,
    )
    return PortalResponse(url=session["url"])


# Webhooks are mounted on the same router under /v1/webhooks/stripe.


@router.post("/webhooks/stripe")
async def stripe_webhook(request: Request) -> dict[str, Any]:
    engine = get_engine(request)
    settings = get_settings(request)
    payload = await request.body()
    signature = request.headers.get("stripe-signature")
    event = parse_event(payload, signature, settings)
    async with engine.begin() as conn:
        result = await process_webhook_event(conn, event)
    return result
