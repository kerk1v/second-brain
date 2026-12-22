from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

import httpx

from app.config import Settings
from app.errors import ProblemException

STRIPE_API_VERSION = "2024-06-20"


class StripeNotConfigured(ProblemException):
    def __init__(self) -> None:
        super().__init__(
            503,
            "billing-not-configured",
            "Subscription billing is not configured on this deployment",
        )


class StripeCallError(ProblemException):
    def __init__(self, detail: str, *, status_code: int | None = None) -> None:
        super().__init__(
            502,
            "stripe-error",
            detail,
            stripe_status=status_code,
        )


def _encode(params: dict[str, Any]) -> str:
    """Encode nested Stripe form parameters (a[b][c]=value)."""
    pairs: list[tuple[str, str]] = []

    def walk(prefix: str, value: Any) -> None:
        if value is None:
            return
        if isinstance(value, dict):
            for key, item in value.items():
                walk(f"{prefix}[{key}]", item)
        elif isinstance(value, (list, tuple)):
            for index, item in enumerate(value):
                walk(f"{prefix}[{index}]", item)
        elif isinstance(value, bool):
            pairs.append((prefix, "true" if value else "false"))
        else:
            pairs.append((prefix, str(value)))

    for key, item in params.items():
        walk(key, item)
    return urlencode(pairs)


async def stripe_post(
    settings: Settings,
    path: str,
    params: dict[str, Any],
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    if not settings.stripe_secret_key:
        raise StripeNotConfigured()
    url = f"{settings.stripe_api_base_url.rstrip('/')}{path}"
    headers = {
        "authorization": f"Bearer {settings.stripe_secret_key}",
        "stripe-version": STRIPE_API_VERSION,
        "content-type": "application/x-www-form-urlencoded",
    }
    timeout = httpx.Timeout(settings.stripe_timeout_seconds)
    try:
        async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
            response = await client.post(url, content=_encode(params), headers=headers)
    except httpx.HTTPError as exc:
        raise StripeCallError("Stripe is unreachable") from exc
    try:
        payload = response.json()
    except ValueError as exc:
        raise StripeCallError("Stripe returned an invalid response") from exc
    if response.status_code >= 400 or not isinstance(payload, dict):
        detail = "Stripe request failed"
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict) and isinstance(error.get("message"), str):
                detail = error["message"][:300]
        raise StripeCallError(detail, status_code=response.status_code)
    return payload


def checkout_params(
    *,
    user_id: str,
    tenant_id: str,
    email: str,
    plan: dict[str, Any],
    interval: str,
    customer_id: str | None,
    app_base_url: str,
    apply_trial: bool,
) -> dict[str, Any]:
    amount = (
        float(plan["yearly_price_usd"]) if interval == "year" else float(plan["monthly_price_usd"])
    )
    success_url = f"{app_base_url.rstrip('/')}/app/{tenant_id}/settings?billing=success"
    cancel_url = f"{app_base_url.rstrip('/')}/app/{tenant_id}/settings?billing=cancelled"
    metadata = {"user_id": user_id, "plan": plan["id"], "interval": interval}
    period_label = "yearly" if interval == "year" else "monthly"
    product_name = f"Second Brain {plan['label']} ({period_label})"
    params: dict[str, Any] = {
        "mode": "subscription",
        "client_reference_id": user_id,
        "line_items": [
            {
                "price_data": {
                    "currency": "usd",
                    "unit_amount": int(round(amount * 100)),
                    "recurring": {"interval": interval},
                    "product_data": {"name": product_name},
                },
                "quantity": 1,
            }
        ],
        "metadata": metadata,
        "subscription_data": {"metadata": metadata},
        "success_url": success_url,
        "cancel_url": cancel_url,
    }
    if customer_id:
        params["customer"] = customer_id
    else:
        params["customer_email"] = email
    trial_days = int(plan.get("trial_days") or 0)
    if apply_trial and trial_days > 0:
        params["subscription_data"]["trial_period_days"] = trial_days
    return params


async def create_checkout_session(
    settings: Settings,
    *,
    user_id: str,
    tenant_id: str,
    email: str,
    plan: dict[str, Any],
    interval: str,
    customer_id: str | None,
    apply_trial: bool,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    params = checkout_params(
        user_id=user_id,
        tenant_id=tenant_id,
        email=email,
        plan=plan,
        interval=interval,
        customer_id=customer_id,
        app_base_url=settings.app_base_url,
        apply_trial=apply_trial,
    )
    session = await stripe_post(settings, "/v1/checkout/sessions", params, transport=transport)
    url = session.get("url")
    if not isinstance(url, str) or not url:
        raise StripeCallError("Stripe did not return a checkout URL")
    return {"url": url, "id": session.get("id")}


async def create_portal_session(
    settings: Settings,
    *,
    customer_id: str,
    tenant_id: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    return_url = (
        settings.stripe_portal_return_url
        or f"{settings.app_base_url.rstrip('/')}/app/{tenant_id}/settings"
    )
    session = await stripe_post(
        settings,
        "/v1/billing_portal/sessions",
        {"customer": customer_id, "return_url": return_url},
        transport=transport,
    )
    url = session.get("url")
    if not isinstance(url, str) or not url:
        raise StripeCallError("Stripe did not return a portal URL")
    return {"url": url}
