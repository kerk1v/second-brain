"""Explicit, BYO-AI summaries for document attachments (ADR 0044).

The flow mirrors the Phase 5 assistant broker: the authenticated user asks to
summarize an attachment, the API extracts text locally, stores a one-use
summary session with the prompt, the Next.js BFF exchanges the session for a
short-lived provider credential, calls the provider, and posts the result back
where it is stored on the attachment and recorded in `ai_usage` with feature
`attachment_summary`.
"""

from __future__ import annotations

import asyncio
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, insert, select, update

from app.ai import assistant_service as svc
from app.ai.adapters import provider_base_url
from app.ai.chunking import estimate_tokens
from app.ai.pricing import get_price
from app.ai.service import (
    check_budget_for_scope,
    decrypt_credential,
    fetch_workspace_settings,
    get_user_settings,
    record_usage,
)
from app.attachments.extract import (
    DocumentExtractionError,
    UnsupportedDocumentError,
    build_summary_excerpt,
    build_summary_messages,
    extract_document_text,
    is_summarizable_content_type,
    sanitize_text,
)
from app.attachments.router import AttachmentOut, _attachment_out, _storage
from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import (
    ai_provider_configs,
    attachment_summary_sessions,
    attachments,
)
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/attachments", tags=["attachments"])
internal_router = APIRouter(prefix="/internal/ai", tags=["ai-internal"])

MAX_SUMMARY_CHARS = 20_000


class SummaryRequest(BaseModel):
    provider: str | None = None
    model: str | None = None
    reasoning_effort: str | None = None


class SummaryPrepareResponse(BaseModel):
    request_id: uuid.UUID
    attachment_id: uuid.UUID
    provider: str
    model: str
    reasoning_effort: str | None = None
    truncated: bool = False


class SummaryCompleteRequest(BaseModel):
    request_id: uuid.UUID
    text: str = Field(default="", max_length=200_000)
    status: Literal["ok", "error", "cancelled"] = "ok"
    error: str | None = Field(default=None, max_length=500)
    usage_reported: bool = False
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cached_input_tokens: int = Field(default=0, ge=0)
    reasoning_tokens: int = Field(default=0, ge=0)
    latency_ms: int | None = Field(default=None, ge=0)


class SummaryCompleteResponse(BaseModel):
    attachment: AttachmentOut
    usage_id: uuid.UUID | None = None
    status: str = "ok"


async def _recent_summary_requests(
    conn: Any, tenant_id: uuid.UUID, user_id: uuid.UUID, window_seconds: int = 60
) -> int:
    since = datetime.now(UTC) - timedelta(seconds=window_seconds)
    value = (
        await conn.execute(
            select(func.count())
            .select_from(attachment_summary_sessions)
            .where(
                attachment_summary_sessions.c.tenant_id == tenant_id,
                attachment_summary_sessions.c.user_id == user_id,
                attachment_summary_sessions.c.created_at >= since,
            )
        )
    ).scalar_one()
    return int(value or 0)


@router.post("/{attachment_id}/summary", response_model=SummaryPrepareResponse, status_code=201)
async def prepare_attachment_summary(
    tenant_id: uuid.UUID,
    attachment_id: uuid.UUID,
    payload: SummaryRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> SummaryPrepareResponse:
    engine = get_engine(request)
    settings = request.app.state.settings
    storage = _storage(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    select(attachments).where(
                        attachments.c.id == attachment_id,
                        attachments.c.tenant_id == tenant_id,
                        attachments.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            raise ProblemException(404, "attachment-not-found", "Attachment not found")
        if row["status"] != "ready":
            raise ProblemException(409, "attachment-state", "Attachment is not ready")
        if not is_summarizable_content_type(str(row["content_type"])):
            raise ProblemException(
                415,
                "attachment-not-summarizable",
                "This file type cannot be summarized",
            )
        workspace = await fetch_workspace_settings(conn, tenant_id)
        if not workspace.get("assistant_enabled"):
            raise ProblemException(
                403,
                "ai-assistant-disabled",
                "AI features are not enabled in this workspace",
            )
        user_settings = await get_user_settings(conn, tenant_id, principal.user_id)
        if user_settings.get("assistant_opt_out"):
            raise ProblemException(
                403,
                "ai-assistant-opted-out",
                "You have opted out of AI features",
            )
        provider, model, reasoning, credential, scope = await svc.resolve_assistant_selection(
            conn,
            tenant_id=tenant_id,
            user_id=principal.user_id,
            workspace=workspace,
            user_settings=user_settings,
            requested_provider=payload.provider,
            requested_model=payload.model,
            requested_reasoning=payload.reasoning_effort,
        )
        await check_budget_for_scope(conn, tenant_id, principal.user_id, scope)
        recent = await _recent_summary_requests(conn, tenant_id, principal.user_id, 60)
        limit = max(1, int(settings.ai_assistant_rate_per_minute))
        if recent >= limit:
            raise ProblemException(
                429,
                "ai-rate-limited",
                "Too many AI requests. Wait a minute and try again.",
                headers={"Retry-After": "60"},
                limit=limit,
                window_seconds=60,
            )
        attachment_info = {
            "id": row["id"],
            "s3_key": row["s3_key"],
            "filename": row["filename"],
            "content_type": row["content_type"],
            "status": row["status"],
        }

    try:
        data, _content_type = await asyncio.to_thread(storage.get_object, attachment_info["s3_key"])
    except Exception as exc:  # noqa: BLE001
        raise ProblemException(
            502, "attachment-unavailable", "Could not read the attachment"
        ) from exc
    try:
        extracted = await asyncio.to_thread(
            extract_document_text, attachment_info["content_type"], data
        )
    except UnsupportedDocumentError as exc:
        raise ProblemException(
            415, "attachment-not-summarizable", "This file type cannot be summarized"
        ) from exc
    except DocumentExtractionError as exc:
        raise ProblemException(422, "attachment-extraction-failed", str(exc)) from exc
    if not extracted.text.strip():
        raise ProblemException(
            422, "attachment-no-text", "No readable text was found in this document"
        )

    excerpt, excerpt_truncated = build_summary_excerpt(extracted.text)
    truncated = bool(excerpt_truncated or extracted.truncated)
    messages = build_summary_messages(
        str(attachment_info["filename"]), excerpt, truncated=truncated
    )
    request_id = new_uuid7()
    now = datetime.now(UTC)
    expires_at = now + timedelta(seconds=int(settings.ai_assistant_stream_ttl_seconds))
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        current = (
            await conn.execute(
                select(attachments.c.id, attachments.c.status).where(
                    attachments.c.id == attachment_id,
                    attachments.c.tenant_id == tenant_id,
                    attachments.c.deleted_at.is_(None),
                )
            )
        ).first()
        if current is None:
            raise ProblemException(404, "attachment-not-found", "Attachment not found")
        if current[1] != "ready":
            raise ProblemException(409, "attachment-state", "Attachment is not ready")
        await conn.execute(
            insert(attachment_summary_sessions).values(
                id=request_id,
                tenant_id=tenant_id,
                user_id=principal.user_id,
                attachment_id=attachment_id,
                provider=provider,
                model=model,
                reasoning_effort=reasoning,
                provider_config_id=credential["id"],
                credential_scope=scope,
                prompt=messages,
                status="pending",
                expires_at=expires_at,
            )
        )
    return SummaryPrepareResponse(
        request_id=request_id,
        attachment_id=attachment_id,
        provider=provider,
        model=model,
        reasoning_effort=reasoning,
        truncated=truncated,
    )


@internal_router.post("/tenants/{tenant_id}/attachment-summary/{request_id}")
async def attachment_summary_credentials(
    tenant_id: uuid.UUID,
    request_id: uuid.UUID,
    request: Request,
    x_assistant_service_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    settings = request.app.state.settings
    expected = settings.assistant_service_token
    if not expected:
        raise ProblemException(503, "assistant-broker-disabled", "Assistant broker is disabled")
    if not x_assistant_service_token or not secrets.compare_digest(
        x_assistant_service_token, expected
    ):
        raise ProblemException(401, "invalid-service-token", "Invalid service token")
    engine = get_engine(request)
    now = datetime.now(UTC)
    async with tenant_transaction(engine, tenant_id, uuid.UUID(int=0)) as conn:
        session = (
            (
                await conn.execute(
                    select(attachment_summary_sessions)
                    .where(
                        attachment_summary_sessions.c.id == request_id,
                        attachment_summary_sessions.c.tenant_id == tenant_id,
                    )
                    .with_for_update()
                )
            )
            .mappings()
            .first()
        )
        if session is None:
            raise ProblemException(404, "summary-not-found", "Summary request not found")
        if session["completed_at"] is not None:
            raise ProblemException(409, "summary-completed", "Summary request already completed")
        if session["consumed_at"] is not None or session["status"] != "pending":
            raise ProblemException(409, "summary-consumed", "Summary request already started")
        if session["expires_at"] <= now:
            raise ProblemException(410, "summary-expired", "Summary request expired")
        credential = (
            (
                await conn.execute(
                    select(ai_provider_configs).where(
                        ai_provider_configs.c.id == session["provider_config_id"],
                        ai_provider_configs.c.tenant_id == tenant_id,
                        ai_provider_configs.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
        if credential is None:
            raise ProblemException(400, "ai-not-configured", "Provider credential is unavailable")
        api_key = decrypt_credential(settings, dict(credential))
        base_url = provider_base_url(settings, session["provider"])
        await conn.execute(
            update(attachment_summary_sessions)
            .where(
                attachment_summary_sessions.c.id == request_id,
                attachment_summary_sessions.c.tenant_id == tenant_id,
            )
            .values(consumed_at=now, status="streaming")
        )
        return {
            "request_id": str(request_id),
            "provider": session["provider"],
            "model": session["model"],
            "reasoning_effort": session["reasoning_effort"],
            "base_url": base_url,
            "api_key": api_key,
            "messages": session["prompt"] or [],
            "max_output_tokens": int(settings.ai_assistant_max_output_tokens),
        }


@router.post("/{attachment_id}/summary/complete", response_model=SummaryCompleteResponse)
async def complete_attachment_summary(
    tenant_id: uuid.UUID,
    attachment_id: uuid.UUID,
    payload: SummaryCompleteRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> SummaryCompleteResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    now = datetime.now(UTC)
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        session = (
            (
                await conn.execute(
                    select(attachment_summary_sessions)
                    .where(
                        attachment_summary_sessions.c.id == payload.request_id,
                        attachment_summary_sessions.c.tenant_id == tenant_id,
                        attachment_summary_sessions.c.user_id == principal.user_id,
                        attachment_summary_sessions.c.attachment_id == attachment_id,
                    )
                    .with_for_update()
                )
            )
            .mappings()
            .first()
        )
        if session is None:
            raise ProblemException(404, "summary-not-found", "Summary request not found")
        if session["completed_at"] is not None:
            row = (
                (
                    await conn.execute(
                        select(attachments).where(
                            attachments.c.id == attachment_id,
                            attachments.c.tenant_id == tenant_id,
                        )
                    )
                )
                .mappings()
                .first()
            )
            if row is None:
                raise ProblemException(404, "attachment-not-found", "Attachment not found")
            return SummaryCompleteResponse(
                attachment=_attachment_out(dict(row), request),
                usage_id=session.get("usage_id"),
                status=session["status"],
            )
        if (
            session["consumed_at"] is None
            and session["expires_at"] <= now
        ):
            raise ProblemException(410, "summary-expired", "Summary request expired")

        status = payload.status
        if status == "ok" or payload.usage_reported:
            if payload.usage_reported and (payload.input_tokens or payload.output_tokens):
                input_tokens = payload.input_tokens
                output_tokens = payload.output_tokens
                estimated = False
            else:
                prompt_text = "\n".join(
                    str(item.get("content", "")) for item in (session["prompt"] or [])
                )
                input_tokens = estimate_tokens(prompt_text) if prompt_text else 0
                output_tokens = estimate_tokens(payload.text) if payload.text else 0
                estimated = True
        else:
            input_tokens, output_tokens, estimated = 0, 0, False

        price = get_price(session["provider"], session["model"], "chat")
        usage_id = await record_usage(
            conn,
            tenant_id=tenant_id,
            user_id=principal.user_id,
            provider_config_id=session["provider_config_id"],
            credential_scope=session["credential_scope"],
            feature="attachment_summary",
            provider=session["provider"],
            model=session["model"],
            reasoning_effort=session["reasoning_effort"],
            price=price,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_input_tokens=payload.cached_input_tokens if payload.usage_reported else 0,
            reasoning_tokens=payload.reasoning_tokens if payload.usage_reported else 0,
            usage_is_estimated=estimated,
            status=status,
            latency_ms=payload.latency_ms,
            request_id=str(session["id"]),
        )
        sanitized_summary = sanitize_text(payload.text).strip()[:MAX_SUMMARY_CHARS]
        if status == "ok" and sanitized_summary:
            await conn.execute(
                update(attachments)
                .where(
                    attachments.c.id == attachment_id,
                    attachments.c.tenant_id == tenant_id,
                )
                .values(
                    summary=sanitized_summary,
                    summary_status="ready",
                    summary_provider=session["provider"],
                    summary_model=session["model"],
                    summary_generated_at=func.now(),
                    updated_at=func.now(),
                )
            )
        elif status != "ok":
            await conn.execute(
                update(attachments)
                .where(
                    attachments.c.id == attachment_id,
                    attachments.c.tenant_id == tenant_id,
                    attachments.c.summary.is_(None),
                )
                .values(summary_status="failed", updated_at=func.now())
            )
        await conn.execute(
            update(attachment_summary_sessions)
            .where(
                attachment_summary_sessions.c.id == payload.request_id,
                attachment_summary_sessions.c.tenant_id == tenant_id,
            )
            .values(completed_at=func.now(), status=status, usage_id=usage_id)
        )
        row = (
            (
                await conn.execute(
                    select(attachments).where(
                        attachments.c.id == attachment_id,
                        attachments.c.tenant_id == tenant_id,
                    )
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        raise ProblemException(404, "attachment-not-found", "Attachment not found")
    return SummaryCompleteResponse(
        attachment=_attachment_out(dict(row), request),
        usage_id=usage_id,
        status=status,
    )
