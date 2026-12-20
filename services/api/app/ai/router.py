from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from app.ai.adapters import ProviderCallError, verify_credential
from app.ai.crypto import CredentialCipher, credential_hint
from app.ai.pricing import PricingError, get_price, load_catalog
from app.ai.registry import (
    LOCAL_EMBEDDING_DIMENSIONS,
    LOCAL_EMBEDDING_MODEL,
    LOCAL_PROVIDER_ID,
    LOCAL_RERANK_MODEL,
    get_provider,
    provider_catalog,
    validate_model_selection,
)
from app.ai.schemas import (
    BackfillResponse,
    CredentialCreate,
    CredentialListResponse,
    CredentialOut,
    CredentialVerifyResponse,
    ProviderListResponse,
    ProviderOut,
    UserAISettingsOut,
    UserAISettingsUpdate,
    WorkspaceAISettingsOut,
    WorkspaceAISettingsUpdate,
)
from app.ai.service import (
    budget_state,
    credential_public,
    ensure_workspace_settings,
    fetch_workspace_settings,
    get_user_settings,
    list_credentials,
    month_bounds,
    resolve_chat_selection,
    upsert_user_settings,
    usage_summary,
)
from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.documents.service import enqueue_outbox
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import ai_provider_configs, ai_workspace_settings
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/ai", tags=["ai"])


def _invalid(code: str, detail: str) -> ProblemException:
    return ProblemException(422, code, detail)


def _validate_model_choice(
    provider: str | None, model: str | None, reasoning: str | None
) -> None:
    if not provider:
        raise _invalid("invalid-provider", "Provider is required")
    if not model:
        raise _invalid("invalid-model", "Model is required")
    try:
        validate_model_selection(provider, model, reasoning)
    except ValueError as exc:
        raise _invalid("invalid-model", str(exc)) from exc


def _validate_embedding_selection(provider: str, model: str) -> None:
    if provider != LOCAL_PROVIDER_ID:
        raise _invalid(
            "invalid-provider",
            "Embeddings are local only (ADR 0029); external embedding providers are not supported",
        )
    try:
        spec = get_provider(provider)
        model_spec = spec.model(model)
    except ValueError as exc:
        raise _invalid("invalid-model", str(exc)) from exc
    if "embeddings" not in model_spec.capabilities:
        raise _invalid(
            "unsupported-capability", f"Model {model!r} does not support embeddings"
        )
    if LOCAL_EMBEDDING_DIMENSIONS not in model_spec.dimensions:
        raise _invalid(
            "unsupported-dimensions",
            f"Model {model!r} cannot produce {LOCAL_EMBEDDING_DIMENSIONS}-dimension embeddings",
        )
    try:
        get_price(provider, model, "embeddings")
    except PricingError as exc:
        raise _invalid("model-not-priced", str(exc)) from exc


def _validate_rerank_selection(provider: str, model: str) -> None:
    if provider != LOCAL_PROVIDER_ID:
        raise _invalid(
            "invalid-provider",
            "Reranking is local only (ADR 0030); external reranker providers are not supported",
        )
    try:
        spec = get_provider(provider)
        model_spec = spec.model(model)
    except ValueError as exc:
        raise _invalid("invalid-model", str(exc)) from exc
    if "rerank" not in model_spec.capabilities:
        raise _invalid("unsupported-capability", f"Model {model!r} does not support rerank")
    try:
        get_price(provider, model, "rerank")
    except PricingError as exc:
        raise _invalid("model-not-priced", str(exc)) from exc


async def _settings_payload(
    conn: AsyncConnection,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, Any]:
    settings = await fetch_workspace_settings(conn, tenant_id)
    user_settings = await get_user_settings(conn, tenant_id, user_id)
    return {
        **settings,
        "monthly_budget_usd": float(settings["monthly_budget_usd"])
        if settings.get("monthly_budget_usd") is not None
        else None,
        "embedding_ready": True,
        "rerank_ready": True,
        "user_monthly_budget_usd": user_settings["monthly_budget_usd"],
    }


@router.get("/providers", response_model=ProviderListResponse)
async def list_providers(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> ProviderListResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    return ProviderListResponse(
        providers=[ProviderOut.model_validate(item) for item in provider_catalog()]
    )


@router.get("/credentials", response_model=CredentialListResponse)
async def get_credentials(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> CredentialListResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        items = await list_credentials(conn, tenant_id, principal.user_id)
    return CredentialListResponse(items=[CredentialOut.model_validate(item) for item in items])


@router.post("/credentials", response_model=CredentialOut, status_code=201)
async def create_credential(
    tenant_id: uuid.UUID,
    payload: CredentialCreate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> CredentialOut:
    engine = get_engine(request)
    role = await authorize_workspace(engine, principal, tenant_id, "member")
    settings = request.app.state.settings
    if payload.scope == "tenant" and role not in ("owner", "admin"):
        raise ProblemException(
            403, "insufficient-role", "Only workspace owners or admins can add tenant credentials"
        )
    try:
        provider_spec = get_provider(payload.provider)
    except ValueError as exc:
        raise _invalid("invalid-provider", str(exc)) from exc
    if not provider_spec.requires_credentials:
        raise _invalid(
            "invalid-provider",
            "The local provider needs no credentials; embeddings and reranking run locally",
        )
    reasoning = payload.default_reasoning_effort
    default_model = payload.default_model
    if reasoning and not default_model:
        default_model = get_provider(payload.provider).default_models.get("chat")
    if default_model or reasoning:
        _validate_model_choice(payload.provider, default_model, reasoning)

    api_key = payload.api_key.strip()
    if len(api_key) < 8:
        raise _invalid("invalid-credential", "API key is too short")
    cipher = CredentialCipher.from_settings(settings)
    try:
        encrypted = cipher.encrypt(api_key)
    except Exception as exc:  # noqa: BLE001
        raise ProblemException(
            503, "ai-credentials-unconfigured", "Credential encryption failed"
        ) from exc
    config: dict[str, Any] = {}
    if default_model:
        config["default_model"] = default_model
    if reasoning:
        config["default_reasoning_effort"] = reasoning
    credential_id = new_uuid7()
    owner_user_id = principal.user_id if payload.scope == "user" else None
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        if payload.scope == "user":
            workspace = await fetch_workspace_settings(conn, tenant_id)
            if not workspace.get("allow_personal_credentials", True):
                raise ProblemException(
                    403,
                    "personal-credentials-disabled",
                    "This workspace does not allow personal AI credentials",
                )
        existing = (
            await conn.execute(
                select(ai_provider_configs.c.id).where(
                    ai_provider_configs.c.tenant_id == tenant_id,
                    ai_provider_configs.c.scope == payload.scope,
                    ai_provider_configs.c.provider == payload.provider,
                    ai_provider_configs.c.deleted_at.is_(None),
                    (
                        ai_provider_configs.c.owner_user_id == principal.user_id
                        if payload.scope == "user"
                        else ai_provider_configs.c.owner_user_id.is_(None)
                    ),
                )
            )
        ).first()
        if existing is not None:
            raise ProblemException(
                409,
                "credential-already-exists",
                "A credential for this provider already exists",
            )
        try:
            await conn.execute(
                ai_provider_configs.insert().values(
                    id=credential_id,
                    tenant_id=tenant_id,
                    scope=payload.scope,
                    owner_user_id=owner_user_id,
                    provider=payload.provider,
                    label=payload.label.strip(),
                    encrypted_credentials=encrypted,
                    credential_hint=credential_hint(api_key),
                    config=config,
                    status="active",
                    created_by=principal.user_id,
                )
            )
        except IntegrityError as exc:
            raise ProblemException(
                409, "credential-already-exists", "A credential for this provider already exists"
            ) from exc
        row = (
            (
                await conn.execute(
                    select(ai_provider_configs).where(
                        ai_provider_configs.c.id == credential_id,
                        ai_provider_configs.c.tenant_id == tenant_id,
                    )
                )
            )
            .mappings()
            .one()
        )
    return CredentialOut.model_validate(await credential_public(row))


async def _visible_credential_row(
    conn: AsyncConnection,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    role: str,
    credential_id: uuid.UUID,
) -> dict[str, Any]:
    row = (
        (
            await conn.execute(
                select(ai_provider_configs).where(
                    ai_provider_configs.c.id == credential_id,
                    ai_provider_configs.c.tenant_id == tenant_id,
                    ai_provider_configs.c.deleted_at.is_(None),
                )
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise ProblemException(404, "credential-not-found", "Credential not found")
    if row["scope"] == "tenant":
        if role not in ("owner", "admin"):
            raise ProblemException(
                403,
                "insufficient-role",
                "Only workspace owners or admins can manage tenant credentials",
            )
    elif row["owner_user_id"] != user_id:
        raise ProblemException(404, "credential-not-found", "Credential not found")
    return dict(row)


@router.post("/credentials/{credential_id}/verify", response_model=CredentialVerifyResponse)
async def verify_credential_endpoint(
    tenant_id: uuid.UUID,
    credential_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> CredentialVerifyResponse:
    engine = get_engine(request)
    role = await authorize_workspace(engine, principal, tenant_id, "member")
    settings = request.app.state.settings
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = await _visible_credential_row(conn, tenant_id, principal.user_id, role, credential_id)
    cipher = CredentialCipher.from_settings(settings)
    try:
        api_key = cipher.decrypt(bytes(row["encrypted_credentials"]))
    except Exception as exc:  # noqa: BLE001
        raise _invalid("credential-unreadable", "Stored credential could not be read") from exc
    transport = getattr(request.app.state, "ai_transport", None)
    try:
        models = await verify_credential(
            settings, row["provider"], api_key, transport=transport
        )
    except ProviderCallError as exc:
        async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
            await conn.execute(
                update(ai_provider_configs)
                .where(
                    ai_provider_configs.c.id == credential_id,
                    ai_provider_configs.c.tenant_id == tenant_id,
                )
                .values(status="invalid", updated_at=func.now())
            )
        raise ProblemException(
            400,
            "provider-verification-failed",
            "The provider rejected this credential",
        ) from exc
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        await conn.execute(
            update(ai_provider_configs)
            .where(
                ai_provider_configs.c.id == credential_id,
                ai_provider_configs.c.tenant_id == tenant_id,
            )
            .values(status="active", last_verified_at=func.now(), updated_at=func.now())
        )
    return CredentialVerifyResponse(status="verified", provider=row["provider"], models=models)


@router.delete("/credentials/{credential_id}", status_code=204)
async def delete_credential(
    tenant_id: uuid.UUID,
    credential_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    role = await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        await _visible_credential_row(conn, tenant_id, principal.user_id, role, credential_id)
        await conn.execute(
            update(ai_provider_configs)
            .where(
                ai_provider_configs.c.id == credential_id,
                ai_provider_configs.c.tenant_id == tenant_id,
            )
            .values(
                deleted_at=func.now(),
                updated_at=func.now(),
                encrypted_credentials=b"",
                credential_hint="",
                status="deleted",
            )
        )
    return Response(status_code=204)


@router.get("/settings", response_model=WorkspaceAISettingsOut)
async def get_ai_settings(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> WorkspaceAISettingsOut:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        payload = await _settings_payload(conn, tenant_id, principal.user_id)
    return WorkspaceAISettingsOut.model_validate(payload)


@router.patch("/settings", response_model=WorkspaceAISettingsOut)
async def update_ai_settings(
    tenant_id: uuid.UUID,
    payload: WorkspaceAISettingsUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> WorkspaceAISettingsOut:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "admin")
    fields = payload.model_fields_set
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        current = await ensure_workspace_settings(conn, tenant_id)
        updates: dict[str, Any] = {"updated_by": principal.user_id, "updated_at": func.now()}
        events: list[tuple[str, dict[str, Any]]] = []

        semantic_enabled = (
            payload.semantic_enabled
            if "semantic_enabled" in fields and payload.semantic_enabled is not None
            else bool(current["semantic_enabled"])
        )
        emb_provider = (
            payload.embedding_provider
            if "embedding_provider" in fields
            else current.get("embedding_provider")
        )
        emb_model = (
            payload.embedding_model
            if "embedding_model" in fields
            else current.get("embedding_model")
        )

        if semantic_enabled:
            emb_provider = emb_provider or LOCAL_PROVIDER_ID
            emb_model = emb_model or LOCAL_EMBEDDING_MODEL
            _validate_embedding_selection(emb_provider, emb_model)
            already_enabled = bool(current["semantic_enabled"])
            same_selection = (
                current.get("embedding_provider") == emb_provider
                and current.get("embedding_model") == emb_model
            )
            if not already_enabled:
                generation = f"gen-{uuid.uuid4().hex}"
                updates.update(
                    {
                        "semantic_enabled": True,
                        "embedding_provider": emb_provider,
                        "embedding_model": emb_model,
                        "embedding_dimensions": LOCAL_EMBEDDING_DIMENSIONS,
                        "embedding_generation": generation,
                        "reembed_status": None,
                        "reembed_target_provider": None,
                        "reembed_target_model": None,
                        "reembed_target_generation": None,
                        "reembed_started_at": None,
                    }
                )
                events.append(
                    (
                        "semantic.backfill",
                        {"generation": generation, "provider": emb_provider, "model": emb_model},
                    )
                )
            elif not same_selection:
                if (
                    current.get("reembed_status") != "pending"
                    or current.get("reembed_target_provider") != emb_provider
                    or current.get("reembed_target_model") != emb_model
                ):
                    target_generation = f"gen-{uuid.uuid4().hex}"
                    updates.update(
                        {
                            "reembed_status": "pending",
                            "reembed_target_provider": emb_provider,
                            "reembed_target_model": emb_model,
                            "reembed_target_generation": target_generation,
                            "reembed_started_at": func.now(),
                        }
                    )
                    events.append(
                        (
                            "semantic.reembed",
                            {
                                "generation": target_generation,
                                "provider": emb_provider,
                                "model": emb_model,
                                "from_generation": current.get("embedding_generation"),
                            },
                        )
                    )
        else:
            if ("embedding_provider" in fields or "embedding_model" in fields) and (
                emb_provider or emb_model
            ):
                emb_provider = emb_provider or LOCAL_PROVIDER_ID
                emb_model = emb_model or LOCAL_EMBEDDING_MODEL
                _validate_embedding_selection(emb_provider, emb_model)
                updates["embedding_provider"] = emb_provider
                updates["embedding_model"] = emb_model
            if "semantic_enabled" in fields:
                updates["semantic_enabled"] = False
                updates.setdefault("embedding_provider", LOCAL_PROVIDER_ID)
                updates.setdefault("embedding_model", LOCAL_EMBEDDING_MODEL)
                if current.get("reembed_status") == "pending":
                    updates.update(
                        {
                            "reembed_status": None,
                            "reembed_target_provider": None,
                            "reembed_target_model": None,
                            "reembed_target_generation": None,
                            "reembed_started_at": None,
                        }
                    )

        rerank_enabled = (
            payload.rerank_enabled
            if "rerank_enabled" in fields and payload.rerank_enabled is not None
            else bool(current["rerank_enabled"])
        )
        rerank_provider = (
            payload.rerank_provider
            if "rerank_provider" in fields
            else current.get("rerank_provider")
        )
        rerank_model = (
            payload.rerank_model if "rerank_model" in fields else current.get("rerank_model")
        )
        if rerank_enabled:
            rerank_provider = rerank_provider or LOCAL_PROVIDER_ID
            rerank_model = rerank_model or LOCAL_RERANK_MODEL
            _validate_rerank_selection(rerank_provider, rerank_model)
            updates.update(
                {
                    "rerank_enabled": True,
                    "rerank_provider": rerank_provider,
                    "rerank_model": rerank_model,
                }
            )
        else:
            if "rerank_enabled" in fields:
                updates["rerank_enabled"] = False
                updates.setdefault("rerank_provider", LOCAL_PROVIDER_ID)
                updates.setdefault("rerank_model", LOCAL_RERANK_MODEL)
            if ("rerank_provider" in fields or "rerank_model" in fields) and (
                rerank_provider or rerank_model
            ):
                rerank_provider = rerank_provider or LOCAL_PROVIDER_ID
                rerank_model = rerank_model or LOCAL_RERANK_MODEL
                _validate_rerank_selection(rerank_provider, rerank_model)
                updates["rerank_provider"] = rerank_provider
                updates["rerank_model"] = rerank_model

        if "monthly_budget_usd" in fields:
            updates["monthly_budget_usd"] = payload.monthly_budget_usd
        if "soft_warning_percent" in fields and payload.soft_warning_percent is not None:
            updates["soft_warning_percent"] = payload.soft_warning_percent
        if (
            "allow_personal_credentials" in fields
            and payload.allow_personal_credentials is not None
        ):
            updates["allow_personal_credentials"] = payload.allow_personal_credentials
        if "assistant_enabled" in fields and payload.assistant_enabled is not None:
            updates["assistant_enabled"] = payload.assistant_enabled
        default_fields = {"default_provider", "default_model", "default_reasoning_effort"}
        if fields & default_fields:
            current_provider = current.get("default_provider")
            current_model = current.get("default_model")
            current_reasoning = current.get("default_reasoning_effort")
            provider = (
                payload.default_provider
                if "default_provider" in fields
                else current_provider
            )
            if provider is None:
                if (
                    ("default_model" in fields and payload.default_model is not None)
                    or (
                        "default_reasoning_effort" in fields
                        and payload.default_reasoning_effort is not None
                    )
                ):
                    raise _invalid(
                        "invalid-model",
                        "A provider is required when choosing a model or reasoning effort",
                    )
                provider = model = reasoning = None
            else:
                provider_changed = "default_provider" in fields and (
                    payload.default_provider != current_provider
                )
                if "default_model" in fields:
                    model = payload.default_model
                elif provider_changed:
                    model = None
                else:
                    model = current_model
                if "default_reasoning_effort" in fields:
                    reasoning = payload.default_reasoning_effort
                elif provider_changed or (
                    "default_model" in fields and payload.default_model != current_model
                ):
                    reasoning = None
                else:
                    reasoning = current_reasoning
            provider, model, reasoning = resolve_chat_selection(provider, model, reasoning)
            updates["default_provider"] = provider
            updates["default_model"] = model
            updates["default_reasoning_effort"] = reasoning

        await conn.execute(
            update(ai_workspace_settings)
            .where(ai_workspace_settings.c.tenant_id == tenant_id)
            .values(**updates)
        )
        for event_type, payload_data in events:
            await enqueue_outbox(
                conn,
                tenant_id=tenant_id,
                event_type=event_type,
                aggregate_type="workspace",
                aggregate_id=tenant_id,
                payload=payload_data,
            )
        result = await _settings_payload(conn, tenant_id, principal.user_id)
    return WorkspaceAISettingsOut.model_validate(result)


@router.post("/semantic/backfill", response_model=BackfillResponse, status_code=202)
async def trigger_semantic_backfill(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> BackfillResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "admin")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        settings = await fetch_workspace_settings(conn, tenant_id)
        if not settings["semantic_enabled"] or not settings["embedding_provider"]:
            raise _invalid("semantic-not-enabled", "Semantic search is not enabled")
        await enqueue_outbox(
            conn,
            tenant_id=tenant_id,
            event_type="semantic.backfill",
            aggregate_type="workspace",
            aggregate_id=tenant_id,
            payload={
                "generation": settings["embedding_generation"],
                "provider": settings["embedding_provider"],
                "model": settings["embedding_model"],
            },
        )
    return BackfillResponse(status="queued")


@router.get("/user-settings", response_model=UserAISettingsOut)
async def get_user_ai_settings(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> UserAISettingsOut:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        data = await get_user_settings(conn, tenant_id, principal.user_id)
    return UserAISettingsOut.model_validate(data)


@router.patch("/user-settings", response_model=UserAISettingsOut)
async def update_user_ai_settings(
    tenant_id: uuid.UUID,
    payload: UserAISettingsUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> UserAISettingsOut:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    fields = payload.model_fields_set
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        current = await get_user_settings(conn, tenant_id, principal.user_id)
        updates: dict[str, Any] = {}
        if "monthly_budget_usd" in fields:
            updates["monthly_budget_usd"] = payload.monthly_budget_usd
        if "assistant_opt_out" in fields and payload.assistant_opt_out is not None:
            updates["assistant_opt_out"] = payload.assistant_opt_out
        default_fields = {"default_provider", "default_model", "default_reasoning_effort"}
        if fields & default_fields:
            provider = (
                payload.default_provider
                if "default_provider" in fields
                else current.get("default_provider")
            )
            if provider is None:
                if (
                    ("default_model" in fields and payload.default_model is not None)
                    or (
                        "default_reasoning_effort" in fields
                        and payload.default_reasoning_effort is not None
                    )
                ):
                    raise _invalid(
                        "invalid-model",
                        "A provider is required when choosing a model or reasoning effort",
                    )
                provider = model = reasoning = None
            else:
                provider_changed = "default_provider" in fields and (
                    payload.default_provider != current.get("default_provider")
                )
                if "default_model" in fields:
                    model = payload.default_model
                elif provider_changed:
                    model = None
                else:
                    model = current.get("default_model")
                if "default_reasoning_effort" in fields:
                    reasoning = payload.default_reasoning_effort
                elif provider_changed or (
                    "default_model" in fields
                    and payload.default_model != current.get("default_model")
                ):
                    reasoning = None
                else:
                    reasoning = current.get("default_reasoning_effort")
            provider, model, reasoning = resolve_chat_selection(provider, model, reasoning)
            updates["default_provider"] = provider
            updates["default_model"] = model
            updates["default_reasoning_effort"] = reasoning
        if updates:
            await upsert_user_settings(conn, tenant_id, principal.user_id, updates)
        data = await get_user_settings(conn, tenant_id, principal.user_id)
    return UserAISettingsOut.model_validate(data)


_PERIOD_RE = re.compile(r"^(\d{4})-(\d{2})$")


def _period_bounds(period: str | None) -> tuple[str, datetime, datetime]:
    if not period:
        start, end = month_bounds()
        return f"{start.year:04d}-{start.month:02d}", start, end
    match = _PERIOD_RE.match(period)
    if not match:
        raise _invalid("invalid-period", "Period must use YYYY-MM format")
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        raise _invalid("invalid-period", "Period month is out of range")
    start = datetime(year, month, 1, tzinfo=UTC)
    if month == 12:
        end = datetime(year + 1, 1, 1, tzinfo=UTC)
    else:
        end = datetime(year, month + 1, 1, tzinfo=UTC)
    return period, start, end


@router.get("/usage")
async def get_ai_usage(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    period: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    engine = get_engine(request)
    role = await authorize_workspace(engine, principal, tenant_id, "member")
    period_label, start, end = _period_bounds(period)
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        budgets = await budget_state(conn, tenant_id, principal.user_id)
        user_summary = await usage_summary(
            conn, tenant_id, start, end, user_id=principal.user_id
        )
        user_summary["budget"] = budgets["user"]
        workspace_summary = None
        if role in ("owner", "admin"):
            workspace_summary = await usage_summary(
                conn, tenant_id, start, end, credential_scope="tenant"
            )
            workspace_summary["budget"] = budgets["tenant"]
    return {
        "period": period_label,
        "currency": "USD",
        "pricing_version": load_catalog().get("version", ""),
        "estimated": True,
        "user": user_summary,
        "workspace": workspace_summary,
    }
