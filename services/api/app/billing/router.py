from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from app.accounts.audit import record_audit
from app.auth.dependencies import authorize_workspace, get_engine, get_principal, get_settings
from app.auth.principal import Principal
from app.billing.plans import (
    active_grant_plan_ids,
    entitlements_for,
    has_active_grant,
    load_plan_catalog,
    normalize_plan_row,
    plan_access_policy,
    resolve_plan,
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


class BillingStatusOut(BaseModel):
    plan: str
    plan_label: str
    access_policy: str = "public"
    plan_source: str | None = None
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


@router.get("/workspaces/{tenant_id}/billing", response_model=BillingStatusOut)
async def get_billing_status(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> BillingStatusOut:
    engine = get_engine(request)
    settings = get_settings(request)
    role = await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = await _tenant_row(conn, tenant_id)
        catalog = await load_plan_catalog(conn)
    tenant_settings = row.get("settings") if isinstance(row.get("settings"), dict) else {}
    plan_id = resolve_plan(tenant_settings, catalog)
    entitlements = entitlements_for(tenant_settings, catalog)
    return BillingStatusOut(
        plan=plan_id,
        plan_label=str(entitlements.get("label") or plan_id),
        access_policy=plan_access_policy(catalog.get(plan_id)),
        plan_source=tenant_settings.get("plan_source"),
        subscription_status=str(tenant_settings.get("subscription_status") or "active"),
        billing_interval=row.get("billing_interval"),
        trial_ends_at=tenant_settings.get("trial_ends_at"),
        current_period_end=row.get("current_period_end"),
        trial_used=bool(tenant_settings.get("trial_used")),
        has_stripe_customer=bool(row.get("stripe_customer_id")),
        has_stripe_subscription=bool(row.get("stripe_subscription_id")),
        billing_configured=bool(settings.stripe_secret_key),
        monthly_price_usd=float(entitlements.get("monthly_price_usd") or 0),
        yearly_price_usd=float(entitlements.get("yearly_price_usd") or 0),
        max_members=int(entitlements.get("max_members") or 0),
        max_documents=int(entitlements.get("max_documents") or 0),
        storage_bytes=int(entitlements.get("storage_bytes") or 0),
        can_manage=role in ("owner", "admin"),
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
        row = await _tenant_row(conn, tenant_id)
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
            conn, plan["id"], principal.user_id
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
        tenant_settings = row.get("settings") if isinstance(row.get("settings"), dict) else {}
        apply_trial = (
            int(plan.get("trial_days") or 0) > 0
            and not row.get("stripe_subscription_id")
            and not tenant_settings.get("trial_used")
        )
        customer_id = row.get("stripe_customer_id")
    session = await create_checkout_session(
        settings,
        tenant_id=str(tenant_id),
        email=principal.email,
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
            target_type="tenant",
            target_id=str(tenant_id),
            metadata={"plan": payload.plan, "interval": payload.interval},
        )
    return CheckoutResponse(url=session["url"])


@router.post("/workspaces/{tenant_id}/billing/activate", response_model=ActivateResponse)
async def activate_plan(
    tenant_id: uuid.UUID,
    payload: ActivateRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> ActivateResponse:
    """Activate a zero-price plan the caller is eligible for without Stripe."""
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "admin")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = await _tenant_row(conn, tenant_id)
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
            conn, plan["id"], principal.user_id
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
        tenant_settings = (
            dict(row.get("settings")) if isinstance(row.get("settings"), dict) else {}
        )
        tenant_settings["plan"] = payload.plan
        tenant_settings["subscription_status"] = "active"
        tenant_settings["plan_source"] = "self_service"
        await conn.execute(
            update(tenants)
            .where(tenants.c.id == tenant_id)
            .values(settings=tenant_settings, updated_at=func.now())
        )
        await record_audit(
            conn,
            tenant_id=tenant_id,
            actor_user_id=principal.user_id,
            action="billing.plan_activated",
            target_type="tenant",
            target_id=str(tenant_id),
            metadata={"plan": payload.plan, "access_policy": policy},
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
        row = await _tenant_row(conn, tenant_id)
        customer_id = row.get("stripe_customer_id")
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
