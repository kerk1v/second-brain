from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.ai.crypto import CredentialCipher
from app.ai.pricing import PriceSnapshot, PricingError, compute_cost, get_price
from app.ai.registry import get_provider, validate_model_selection
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import (
    ai_provider_configs,
    ai_usage,
    ai_user_settings,
    ai_workspace_settings,
)
from app.tenancy import tenant_transaction

DEFAULT_WORKSPACE_SETTINGS: dict[str, Any] = {
    "semantic_enabled": False,
    "embedding_provider": "local",
    "embedding_model": "intfloat/multilingual-e5-small",
    "embedding_dimensions": 384,
    "embedding_generation": "gen-default",
    "rerank_enabled": False,
    "rerank_provider": "local",
    "rerank_model": "ms-marco-MiniLM-L-6-v2",
    "monthly_budget_usd": None,
    "soft_warning_percent": 80,
    "allow_personal_credentials": True,
    "assistant_enabled": False,
    "default_provider": None,
    "default_model": None,
    "default_reasoning_effort": None,
    "reembed_status": None,
    "reembed_target_provider": None,
    "reembed_target_model": None,
    "reembed_target_generation": None,
    "reembed_started_at": None,
}


def month_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    current = (now or datetime.now(UTC)).astimezone(UTC)
    start = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


def settings_row_to_dict(row: Any) -> dict[str, Any]:
    if row is None:
        return dict(DEFAULT_WORKSPACE_SETTINGS)
    data = dict(row)
    for key, value in DEFAULT_WORKSPACE_SETTINGS.items():
        data.setdefault(key, value)
    return data


async def fetch_workspace_settings(conn: AsyncConnection, tenant_id: uuid.UUID) -> dict[str, Any]:
    row = (
        (
            await conn.execute(
                select(ai_workspace_settings).where(ai_workspace_settings.c.tenant_id == tenant_id)
            )
        )
        .mappings()
        .first()
    )
    return settings_row_to_dict(row)


async def ensure_workspace_settings(
    conn: AsyncConnection, tenant_id: uuid.UUID
) -> dict[str, Any]:
    await conn.execute(
        pg_insert(ai_workspace_settings)
        .values(tenant_id=tenant_id)
        .on_conflict_do_nothing(index_elements=["tenant_id"])
    )
    return await fetch_workspace_settings(conn, tenant_id)


async def credential_public(row: Any) -> dict[str, Any]:
    data = dict(row)
    config = data.get("config") or {}
    return {
        "id": data["id"],
        "provider": data["provider"],
        "scope": data["scope"],
        "label": data.get("label") or "",
        "credential_hint": data.get("credential_hint") or "",
        "status": data.get("status") or "active",
        "config": config,
        "last_verified_at": data.get("last_verified_at"),
        "created_at": data.get("created_at"),
        "updated_at": data.get("updated_at"),
    }


async def list_credentials(
    conn: AsyncConnection, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> list[dict[str, Any]]:
    rows = (
        (
            await conn.execute(
                select(ai_provider_configs)
                .where(
                    ai_provider_configs.c.tenant_id == tenant_id,
                    ai_provider_configs.c.deleted_at.is_(None),
                    (
                        (ai_provider_configs.c.scope == "tenant")
                        | (
                            (ai_provider_configs.c.scope == "user")
                            & (ai_provider_configs.c.owner_user_id == user_id)
                        )
                    ),
                )
                .order_by(ai_provider_configs.c.created_at)
            )
        )
        .mappings()
        .all()
    )
    return [await credential_public(row) for row in rows]


async def find_tenant_credential(
    conn: AsyncConnection, tenant_id: uuid.UUID, provider: str
) -> Any | None:
    return (
        (
            await conn.execute(
                select(ai_provider_configs).where(
                    ai_provider_configs.c.tenant_id == tenant_id,
                    ai_provider_configs.c.scope == "tenant",
                    ai_provider_configs.c.provider == provider,
                    ai_provider_configs.c.deleted_at.is_(None),
                    ai_provider_configs.c.status != "invalid",
                )
            )
        )
        .mappings()
        .first()
    )


async def resolve_provider_credential(
    conn: AsyncConnection,
    *,
    tenant_id: uuid.UUID,
    provider: str,
    user_id: uuid.UUID,
    allow_personal: bool,
    tenant_only: bool = False,
) -> dict[str, Any] | None:
    """Return decrypted credential info: tenant credential first, then owner's personal key."""
    row = await find_tenant_credential(conn, tenant_id, provider)
    if row is None and not tenant_only and allow_personal:
        row = (
            (
                await conn.execute(
                    select(ai_provider_configs).where(
                        ai_provider_configs.c.tenant_id == tenant_id,
                        ai_provider_configs.c.scope == "user",
                        ai_provider_configs.c.owner_user_id == user_id,
                        ai_provider_configs.c.provider == provider,
                        ai_provider_configs.c.deleted_at.is_(None),
                        ai_provider_configs.c.status != "invalid",
                    )
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        return None
    return dict(row)


def decrypt_credential(settings, row: dict[str, Any]) -> str:  # noqa: ANN001
    cipher = CredentialCipher.from_settings(settings)
    return cipher.decrypt(bytes(row["encrypted_credentials"]))


async def get_user_settings(
    conn: AsyncConnection, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> dict[str, Any]:
    row = (
        (
            await conn.execute(
                select(ai_user_settings).where(
                    ai_user_settings.c.tenant_id == tenant_id,
                    ai_user_settings.c.user_id == user_id,
                )
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        return {
            "monthly_budget_usd": None,
            "default_provider": None,
            "default_model": None,
            "default_reasoning_effort": None,
            "assistant_opt_out": False,
        }
    budget = row["monthly_budget_usd"]
    return {
        "monthly_budget_usd": float(budget) if budget is not None else None,
        "default_provider": row.get("default_provider"),
        "default_model": row.get("default_model"),
        "default_reasoning_effort": row.get("default_reasoning_effort"),
        "assistant_opt_out": bool(row.get("assistant_opt_out")),
    }


async def upsert_user_settings(
    conn: AsyncConnection,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    updates: dict[str, Any],
) -> None:
    await conn.execute(
        pg_insert(ai_user_settings)
        .values(tenant_id=tenant_id, user_id=user_id, updated_at=func.now())
        .on_conflict_do_nothing(index_elements=["tenant_id", "user_id"])
    )
    if updates:
        await conn.execute(
            update(ai_user_settings)
            .where(
                ai_user_settings.c.tenant_id == tenant_id,
                ai_user_settings.c.user_id == user_id,
            )
            .values(**updates, updated_at=func.now())
        )


async def upsert_user_budget(
    conn: AsyncConnection,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    monthly_budget_usd: Decimal | None,
) -> None:
    await upsert_user_settings(
        conn, tenant_id, user_id, {"monthly_budget_usd": monthly_budget_usd}
    )


def resolve_chat_selection(
    provider: str | None,
    model: str | None,
    reasoning_effort: str | None,
) -> tuple[str | None, str | None, str | None]:
    """Validate a chat/reasoning selection against the registry and price catalog.

    Returns the normalised ``(provider, model, reasoning_effort)`` tuple. The
    provider must be a credentialed chat provider; when only a provider is
    given its default chat model is chosen.
    """
    reasoning = reasoning_effort or None
    if provider is None:
        if model is not None or reasoning is not None:
            raise ProblemException(
                422,
                "invalid-model",
                "A provider is required when choosing a model or reasoning effort",
            )
        return None, None, None
    try:
        spec = get_provider(provider)
    except ValueError as exc:
        raise ProblemException(422, "invalid-provider", str(exc)) from exc
    if not spec.requires_credentials or "chat" not in spec.capabilities:
        raise ProblemException(
            422,
            "invalid-provider",
            f"Provider {provider!r} is not a chat provider",
        )
    chosen_model = model or spec.default_models.get("chat")
    if not chosen_model:
        chat_models = [item.model for item in spec.models if "chat" in item.capabilities]
        chosen_model = chat_models[0] if chat_models else None
    if not chosen_model:
        raise ProblemException(
            422, "invalid-model", f"Provider {provider!r} has no chat models"
        )
    try:
        model_spec = spec.model(chosen_model)
    except ValueError as exc:
        raise ProblemException(422, "invalid-model", str(exc)) from exc
    if "chat" not in model_spec.capabilities:
        raise ProblemException(
            422,
            "unsupported-capability",
            f"Model {chosen_model!r} does not support chat",
        )
    try:
        validate_model_selection(provider, chosen_model, reasoning)
    except ValueError as exc:
        raise ProblemException(422, "invalid-reasoning", str(exc)) from exc
    try:
        get_price(provider, chosen_model, "chat")
    except PricingError as exc:
        raise ProblemException(422, "model-not-priced", str(exc)) from exc
    return provider, chosen_model, reasoning


def _budget_status(spent: Decimal, budget: Decimal | None, soft_percent: int) -> dict[str, Any]:
    if budget is None:
        return {
            "monthly_budget_usd": None,
            "spent_usd": float(spent),
            "ratio": None,
            "soft_limit_reached": False,
            "hard_cap_reached": False,
        }
    ratio = float(spent / budget) if budget > 0 else None
    soft_threshold = budget * Decimal(soft_percent) / Decimal(100)
    return {
        "monthly_budget_usd": float(budget),
        "spent_usd": float(spent),
        "ratio": round(ratio, 4) if ratio is not None else None,
        "soft_limit_reached": spent >= soft_threshold,
        "hard_cap_reached": spent >= budget,
    }


async def _month_spend(
    conn: AsyncConnection,
    tenant_id: uuid.UUID,
    start: datetime,
    end: datetime,
    *,
    credential_scope: str | None = None,
    user_id: uuid.UUID | None = None,
) -> Decimal:
    stmt = select(func.coalesce(func.sum(ai_usage.c.estimated_cost), 0)).where(
        ai_usage.c.tenant_id == tenant_id,
        ai_usage.c.created_at >= start,
        ai_usage.c.created_at < end,
    )
    if credential_scope is not None:
        stmt = stmt.where(ai_usage.c.credential_scope == credential_scope)
    if user_id is not None:
        stmt = stmt.where(ai_usage.c.user_id == user_id)
    value = (await conn.execute(stmt)).scalar_one()
    return Decimal(str(value or 0))


async def budget_state(
    conn: AsyncConnection,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID | None,
) -> dict[str, Any]:
    workspace = await fetch_workspace_settings(conn, tenant_id)
    start, end = month_bounds()
    tenant_spent = await _month_spend(
        conn, tenant_id, start, end, credential_scope="tenant"
    )
    tenant_budget = workspace.get("monthly_budget_usd")
    soft_percent = int(workspace.get("soft_warning_percent") or 80)
    state: dict[str, Any] = {
        "tenant": _budget_status(
            tenant_spent,
            Decimal(str(tenant_budget)) if tenant_budget is not None else None,
            soft_percent,
        ),
        "user": None,
    }
    if user_id is not None:
        user_spent = await _month_spend(conn, tenant_id, start, end, user_id=user_id)
        user_row = (
            await conn.execute(
                select(ai_user_settings.c.monthly_budget_usd).where(
                    ai_user_settings.c.tenant_id == tenant_id,
                    ai_user_settings.c.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        state["user"] = _budget_status(
            user_spent,
            Decimal(str(user_row)) if user_row is not None else None,
            soft_percent,
        )
    return state


async def check_budget_for_scope(
    conn: AsyncConnection,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID | None,
    credential_scope: str,
) -> None:
    state = await budget_state(conn, tenant_id, user_id)
    if credential_scope == "tenant" and state["tenant"]["hard_cap_reached"]:
        raise ProblemException(
            429,
            "ai-budget-exceeded",
            "The workspace monthly AI budget has been reached",
            budget=state["tenant"],
        )
    if user_id is not None and state["user"] and state["user"]["hard_cap_reached"]:
        raise ProblemException(
            429,
            "ai-budget-exceeded",
            "Your monthly AI budget has been reached",
            budget=state["user"],
        )


async def record_usage(
    conn: AsyncConnection,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID | None,
    provider_config_id: uuid.UUID | None,
    credential_scope: str | None,
    feature: str,
    provider: str,
    model: str,
    price: PriceSnapshot,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cached_input_tokens: int = 0,
    reasoning_tokens: int = 0,
    request_units: int = 1,
    usage_is_estimated: bool = False,
    reasoning_effort: str | None = None,
    status: str = "ok",
    latency_ms: int | None = None,
    request_id: str | None = None,
) -> uuid.UUID:
    usage_id = new_uuid7()
    total_tokens = input_tokens + output_tokens
    estimated_cost = compute_cost(
        price,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_input_tokens=cached_input_tokens,
        reasoning_tokens=reasoning_tokens,
        request_units=request_units,
    )
    await conn.execute(
        insert(ai_usage).values(
            id=usage_id,
            tenant_id=tenant_id,
            user_id=user_id,
            provider_config_id=provider_config_id,
            credential_scope=credential_scope,
            feature=feature,
            provider=provider,
            model=model,
            reasoning_effort=reasoning_effort,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_input_tokens=cached_input_tokens,
            reasoning_tokens=reasoning_tokens,
            total_tokens=total_tokens,
            request_units=request_units,
            usage_is_estimated=usage_is_estimated,
            price_version=price.version,
            input_price_per_million=price.input_price_per_million,
            output_price_per_million=price.output_price_per_million,
            cached_input_price_per_million=price.cached_input_price_per_million,
            reasoning_price_per_million=price.reasoning_price_per_million,
            request_price_usd=price.request_price_usd,
            currency=price.currency,
            estimated_cost=estimated_cost,
            latency_ms=latency_ms,
            status=status,
            request_id=request_id,
        )
    )
    return usage_id


async def record_usage_standalone(
    engine: AsyncEngine,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID | None,
    actor_user_id: uuid.UUID | None,
    **kwargs: Any,
) -> uuid.UUID:
    session_user = actor_user_id or user_id or uuid.UUID(int=0)
    async with tenant_transaction(engine, tenant_id, session_user) as conn:
        return await record_usage(conn, tenant_id=tenant_id, user_id=user_id, **kwargs)


async def usage_summary(
    conn: AsyncConnection,
    tenant_id: uuid.UUID,
    start: datetime,
    end: datetime,
    *,
    user_id: uuid.UUID | None = None,
    credential_scope: str | None = None,
) -> dict[str, Any]:
    filters = [
        ai_usage.c.tenant_id == tenant_id,
        ai_usage.c.created_at >= start,
        ai_usage.c.created_at < end,
    ]
    if user_id is not None:
        filters.append(ai_usage.c.user_id == user_id)
    if credential_scope is not None:
        filters.append(ai_usage.c.credential_scope == credential_scope)
    rows = (
        (
            await conn.execute(
                select(
                    ai_usage.c.feature,
                    ai_usage.c.provider,
                    ai_usage.c.model,
                    ai_usage.c.input_tokens,
                    ai_usage.c.output_tokens,
                    ai_usage.c.total_tokens,
                    ai_usage.c.estimated_cost,
                    ai_usage.c.currency,
                ).where(*filters)
            )
        )
        .mappings()
        .all()
    )
    total_cost = Decimal("0")
    input_tokens = 0
    output_tokens = 0
    total_tokens = 0
    currency = "USD"
    by_feature: dict[str, dict[str, Any]] = {}
    by_model: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        cost = Decimal(str(row["estimated_cost"] or 0))
        total_cost += cost
        input_tokens += int(row["input_tokens"] or 0)
        output_tokens += int(row["output_tokens"] or 0)
        total_tokens += int(row["total_tokens"] or 0)
        currency = row["currency"] or currency
        feature_entry = by_feature.setdefault(
            row["feature"],
            {"feature": row["feature"], "requests": 0, "total_tokens": 0, "estimated_cost": 0.0},
        )
        feature_entry["requests"] += 1
        feature_entry["total_tokens"] += int(row["total_tokens"] or 0)
        feature_entry["estimated_cost"] = float(
            Decimal(str(feature_entry["estimated_cost"])) + cost
        )
        model_key = (row["provider"], row["model"])
        model_entry = by_model.setdefault(
            model_key,
            {
                "provider": row["provider"],
                "model": row["model"],
                "requests": 0,
                "total_tokens": 0,
                "estimated_cost": 0.0,
            },
        )
        model_entry["requests"] += 1
        model_entry["total_tokens"] += int(row["total_tokens"] or 0)
        model_entry["estimated_cost"] = float(
            Decimal(str(model_entry["estimated_cost"])) + cost
        )
    return {
        "requests": len(rows),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "estimated_cost": float(total_cost),
        "currency": currency,
        "by_feature": list(by_feature.values()),
        "by_model": list(by_model.values()),
    }
