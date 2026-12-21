from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.accounts.audit import record_audit
from app.billing.plans import DEFAULT_PLAN, load_plan_catalog
from app.config import Settings
from app.errors import ProblemException
from app.models import stripe_events, tenants

STATUS_MAP = {
    "active": "active",
    "trialing": "trialing",
    "past_due": "past_due",
    "paused": "paused",
    "canceled": "canceled",
    "unpaid": "past_due",
    "incomplete": "past_due",
    "incomplete_expired": "canceled",
}


def verify_signature(
    payload: bytes, header: str | None, secret: str, tolerance: int
) -> None:
    if not header:
        raise ProblemException(400, "invalid-signature", "Missing Stripe signature")
    timestamp: str | None = None
    signatures: list[str] = []
    for part in header.split(","):
        key, _, value = part.strip().partition("=")
        if key == "t":
            timestamp = value
        elif key == "v1":
            signatures.append(value)
    if not timestamp or not signatures:
        raise ProblemException(400, "invalid-signature", "Malformed Stripe signature")
    try:
        timestamp_int = int(timestamp)
    except ValueError as exc:
        raise ProblemException(400, "invalid-signature", "Malformed Stripe signature") from exc
    if tolerance > 0 and abs(int(time.time()) - timestamp_int) > tolerance:
        raise ProblemException(400, "signature-expired", "Stripe signature timestamp is too old")
    signed = f"{timestamp}.".encode() + payload
    expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, candidate) for candidate in signatures):
        raise ProblemException(400, "invalid-signature", "Stripe signature does not match")


def _unix_to_datetime(value: Any) -> datetime | None:
    if isinstance(value, (int, float)) and value > 0:
        return datetime.fromtimestamp(float(value), tz=UTC)
    return None


def _metadata(obj: dict[str, Any]) -> dict[str, str]:
    meta = obj.get("metadata")
    if isinstance(meta, dict):
        return {str(k): str(v) for k, v in meta.items() if v is not None}
    return {}


async def _find_tenant(conn: AsyncConnection, data: dict[str, Any]) -> Any | None:
    meta = _metadata(data)
    tenant_id: uuid.UUID | None = None
    if meta.get("tenant_id"):
        try:
            tenant_id = uuid.UUID(meta["tenant_id"])
        except ValueError:
            tenant_id = None
    if tenant_id is not None:
        row = (
            (await conn.execute(select(tenants).where(tenants.c.id == tenant_id)))
            .mappings()
            .first()
        )
        if row is not None:
            return row
    customer_id = data.get("customer")
    if isinstance(customer_id, str) and customer_id:
        row = (
            (
                await conn.execute(
                    select(tenants).where(tenants.c.stripe_customer_id == customer_id)
                )
            )
            .mappings()
            .first()
        )
        if row is not None:
            return row
    client_ref = data.get("client_reference_id")
    if isinstance(client_ref, str) and client_ref:
        try:
            ref_id = uuid.UUID(client_ref)
        except ValueError:
            return None
        return (
            (await conn.execute(select(tenants).where(tenants.c.id == ref_id)))
            .mappings()
            .first()
        )
    return None


async def _save_settings(conn: AsyncConnection, tenant_row: Any, updates: dict[str, Any]) -> None:
    await conn.execute(select(func.set_config("app.tenant_id", str(tenant_row["id"]), True)))
    current = tenant_row.get("settings") if isinstance(tenant_row.get("settings"), dict) else {}
    merged = {**current, **updates}
    await conn.execute(
        update(tenants)
        .where(tenants.c.id == tenant_row["id"])
        .values(settings=merged, updated_at=func.now())
    )


async def _apply_subscription_state(
    conn: AsyncConnection,
    tenant_row: Any,
    data: dict[str, Any],
    *,
    status: str,
    interval: str | None,
    plan_id: str | None,
) -> None:
    catalog = await load_plan_catalog(conn)
    chosen_plan = plan_id if plan_id in catalog else None
    settings_updates: dict[str, Any] = {"subscription_status": status}
    if chosen_plan:
        settings_updates["plan"] = chosen_plan
    values: dict[str, Any] = {"updated_at": func.now()}
    meta = _metadata(data)
    tenant_id_str = str(tenant_row["id"]) if tenant_row else None
    values["stripe_customer_id"] = data.get("customer") or tenant_row.get(
        "stripe_customer_id"
    )
    values["stripe_subscription_id"] = data.get("id") or tenant_row.get(
        "stripe_subscription_id"
    )
    if interval in ("month", "year"):
        values["billing_interval"] = interval
    period_end = _unix_to_datetime(data.get("current_period_end"))
    if period_end is not None:
        values["current_period_end"] = period_end
    trial_end = _unix_to_datetime(data.get("trial_end"))
    if trial_end is not None and status == "trialing":
        settings_updates["trial_ends_at"] = trial_end.isoformat()
    settings_updates["trial_used"] = True
    await _save_settings(conn, tenant_row, settings_updates)
    await conn.execute(update(tenants).where(tenants.c.id == tenant_row["id"]).values(**values))
    await record_audit(
        conn,
        tenant_id=tenant_row["id"],
        actor_user_id=None,
        action="billing.subscription_synced",
        target_type="tenant",
        target_id=tenant_id_str,
        metadata={"status": status, "plan": chosen_plan, "interval": interval, "meta": meta},
    )


async def _downgrade_to_free(conn: AsyncConnection, tenant_row: Any) -> None:
    await _save_settings(
        conn,
        tenant_row,
        {"plan": DEFAULT_PLAN, "subscription_status": "canceled"},
    )
    await conn.execute(
        update(tenants)
        .where(tenants.c.id == tenant_row["id"])
        .values(
            stripe_subscription_id=None,
            billing_interval=None,
            current_period_end=None,
            updated_at=func.now(),
        )
    )
    await record_audit(
        conn,
        tenant_id=tenant_row["id"],
        actor_user_id=None,
        action="billing.subscription_ended",
        target_type="tenant",
        target_id=str(tenant_row["id"]),
        metadata={"plan": DEFAULT_PLAN},
    )


async def apply_event(
    conn: AsyncConnection, event_type: str, data: dict[str, Any]
) -> dict[str, Any]:
    if event_type == "checkout.session.completed":
        if data.get("mode") not in (None, "subscription"):
            return {"handled": False}
        tenant_row = await _find_tenant(conn, data)
        if tenant_row is None:
            return {"handled": False}
        meta = _metadata(data)
        plan_id = meta.get("plan")
        interval = meta.get("interval")
        catalog = await load_plan_catalog(conn)
        if plan_id not in catalog:
            plan_id = None
        if interval not in ("month", "year"):
            interval = None
        settings_updates: dict[str, Any] = {"trial_used": True}
        if plan_id:
            settings_updates["plan"] = plan_id
        await _save_settings(conn, tenant_row, settings_updates)
        values: dict[str, Any] = {
            "updated_at": func.now(),
            "stripe_customer_id": data.get("customer"),
        }
        if data.get("subscription"):
            values["stripe_subscription_id"] = data.get("subscription")
        if interval:
            values["billing_interval"] = interval
        await conn.execute(update(tenants).where(tenants.c.id == tenant_row["id"]).values(**values))
        await record_audit(
            conn,
            tenant_id=tenant_row["id"],
            actor_user_id=None,
            action="billing.checkout_completed",
            target_type="tenant",
            target_id=str(tenant_row["id"]),
            metadata={"plan": plan_id, "interval": interval},
        )
        return {"handled": True}
    if event_type in (
        "customer.subscription.created",
        "customer.subscription.updated",
        "customer.subscription.deleted",
    ):
        tenant_row = await _find_tenant(conn, data)
        if tenant_row is None:
            return {"handled": False}
        meta = _metadata(data)
        stripe_status = str(data.get("status") or "")
        if event_type == "customer.subscription.deleted" or stripe_status == "canceled":
            await _downgrade_to_free(conn, tenant_row)
            return {"handled": True}
        status = STATUS_MAP.get(stripe_status, "past_due")
        interval = meta.get("interval")
        if interval not in ("month", "year"):
            items_payload = data.get("items")
            items = (
                items_payload.get("data", []) if isinstance(items_payload, dict) else []
            )
            recurrence = None
            if items and isinstance(items[0], dict):
                price = items[0].get("price") or {}
                recurrence = (price.get("recurring") or {}).get("interval")
            interval = recurrence
        await _apply_subscription_state(
            conn,
            tenant_row,
            data,
            status=status,
            interval=interval,
            plan_id=meta.get("plan"),
        )
        return {"handled": True}
    if event_type in ("invoice.paid", "invoice.payment_failed"):
        tenant_row = await _find_tenant(conn, data)
        if tenant_row is None:
            return {"handled": False}
        current_settings = (
            tenant_row.get("settings") if isinstance(tenant_row.get("settings"), dict) else {}
        )
        current_status = str(current_settings.get("subscription_status") or "active")
        if event_type == "invoice.payment_failed":
            if tenant_row.get("stripe_subscription_id") is None:
                return {"handled": False}
            status = "past_due"
        else:
            # A paid invoice (including $0 trial invoices) only clears a past-due
            # state; it must not turn an active trial into "active".
            status = "active" if current_status == "past_due" else current_status
        await _save_settings(conn, tenant_row, {"subscription_status": status})
        await record_audit(
            conn,
            tenant_id=tenant_row["id"],
            actor_user_id=None,
            action="billing.invoice_updated",
            target_type="tenant",
            target_id=str(tenant_row["id"]),
            metadata={"status": status},
        )
        return {"handled": True}
    return {"handled": False}


async def process_webhook_event(
    conn: AsyncConnection, event: dict[str, Any]
) -> dict[str, Any]:
    event_id = str(event.get("id") or "")
    event_type = str(event.get("type") or "")
    if not event_id or not event_type:
        raise ProblemException(400, "invalid-webhook", "Missing Stripe event id or type")
    inserted = (
        await conn.execute(
            pg_insert(stripe_events)
            .values(event_id=event_id, event_type=event_type)
            .on_conflict_do_nothing(index_elements=["event_id"])
            .returning(stripe_events.c.event_id)
        )
    ).scalar_one_or_none()
    if inserted is None:
        return {"received": True, "duplicate": True, "handled": False}
    event_data = event.get("data")
    data_object = event_data.get("object") if isinstance(event_data, dict) else {}
    result = await apply_event(
        conn, event_type, data_object if isinstance(data_object, dict) else {}
    )
    return {"received": True, "duplicate": False, "event_type": event_type, **result}


def parse_event(payload: bytes, signature: str | None, settings: Settings) -> dict[str, Any]:
    if not settings.stripe_webhook_secret:
        raise ProblemException(
            503, "billing-not-configured", "Stripe webhooks are not configured on this deployment"
        )
    verify_signature(
        payload,
        signature,
        settings.stripe_webhook_secret,
        settings.stripe_webhook_tolerance_seconds,
    )
    try:
        event = json.loads(payload)
    except ValueError as exc:
        raise ProblemException(400, "invalid-webhook", "Webhook body is not valid JSON") from exc
    if not isinstance(event, dict):
        raise ProblemException(400, "invalid-webhook", "Webhook body must be an object")
    return event
