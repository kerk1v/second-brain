from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy import func, insert, select, update

from app.ai import assistant_service as svc
from app.ai.adapters import provider_base_url
from app.ai.assistant_schemas import (
    ActionResolutionResponse,
    AssistantCompleteRequest,
    AssistantCompleteResponse,
    AssistantContextResponse,
    AssistantRequest,
    CitationOut,
    MessageOut,
    PendingActionOut,
    ThreadCreate,
    ThreadDetail,
    ThreadListResponse,
    ThreadSummary,
)
from app.ai.schemas import CredentialOut  # noqa: F401  (keeps schema imports grouped)
from app.ai.service import (
    budget_state,
    check_budget_for_scope,
    decrypt_credential,
    fetch_workspace_settings,
    get_user_settings,
)
from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import (
    ai_messages,
    ai_pending_actions,
    ai_provider_configs,
    ai_stream_sessions,
    ai_threads,
)
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/ai", tags=["ai-assistant"])
internal_router = APIRouter(prefix="/internal/ai", tags=["ai-internal"])


def _thread_summary(row: Any) -> ThreadSummary:
    return ThreadSummary(
        id=row["id"],
        title=row["title"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _message_out(row: Any) -> MessageOut:
    return MessageOut(
        id=row["id"],
        role=row["role"],
        mode=row["mode"],
        content=row["content"],
        citations=[CitationOut.model_validate(item) for item in (row["citations"] or [])],
        provider=row.get("provider"),
        model=row.get("model"),
        reasoning_effort=row.get("reasoning_effort"),
        usage_id=row.get("usage_id"),
        created_at=row["created_at"],
    )


@router.get("/threads", response_model=ThreadListResponse)
async def list_threads(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> ThreadListResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        rows = (
            (
                await conn.execute(
                    select(ai_threads)
                    .where(
                        ai_threads.c.tenant_id == tenant_id,
                        ai_threads.c.user_id == principal.user_id,
                        ai_threads.c.deleted_at.is_(None),
                    )
                    .order_by(ai_threads.c.updated_at.desc(), ai_threads.c.id.desc())
                    .limit(50)
                )
            )
            .mappings()
            .all()
        )
    return ThreadListResponse(items=[_thread_summary(row) for row in rows])


@router.post("/threads", response_model=ThreadSummary, status_code=201)
async def create_thread(
    tenant_id: uuid.UUID,
    payload: ThreadCreate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> ThreadSummary:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    thread_id = new_uuid7()
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    insert(ai_threads)
                    .values(
                        id=thread_id,
                        tenant_id=tenant_id,
                        user_id=principal.user_id,
                        title=payload.title.strip()[:200],
                    )
                    .returning(ai_threads)
                )
            )
            .mappings()
            .one()
        )
    return _thread_summary(row)


@router.get("/threads/{thread_id}", response_model=ThreadDetail)
async def get_thread(
    tenant_id: uuid.UUID,
    thread_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> ThreadDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        thread = await svc.fetch_thread(conn, tenant_id, principal.user_id, thread_id)
        message_rows = (
            (
                await conn.execute(
                    select(ai_messages)
                    .where(
                        ai_messages.c.tenant_id == tenant_id,
                        ai_messages.c.thread_id == thread_id,
                    )
                    .order_by(ai_messages.c.created_at.asc(), ai_messages.c.id.asc())
                )
            )
            .mappings()
            .all()
        )
        actions = await svc.list_thread_actions(conn, tenant_id, thread_id)
    return ThreadDetail(
        id=thread["id"],
        title=thread["title"],
        created_at=thread["created_at"],
        updated_at=thread["updated_at"],
        messages=[_message_out(row) for row in message_rows],
        pending_actions=[PendingActionOut.model_validate(item) for item in actions],
    )


@router.delete("/threads/{thread_id}", status_code=204)
async def delete_thread(
    tenant_id: uuid.UUID,
    thread_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        result = await conn.execute(
            update(ai_threads)
            .where(
                ai_threads.c.id == thread_id,
                ai_threads.c.tenant_id == tenant_id,
                ai_threads.c.user_id == principal.user_id,
                ai_threads.c.deleted_at.is_(None),
            )
            .values(deleted_at=func.now(), updated_at=func.now())
            .returning(ai_threads.c.id)
        )
        if result.scalar_one_or_none() is None:
            raise ProblemException(404, "thread-not-found", "Thread not found")
    return Response(status_code=204)


@router.post("/assistant/context", response_model=AssistantContextResponse)
async def prepare_assistant(
    tenant_id: uuid.UUID,
    payload: AssistantRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> AssistantContextResponse:
    engine = get_engine(request)
    settings = request.app.state.settings
    await authorize_workspace(engine, principal, tenant_id, "member")
    history: list[dict[str, str]] = []
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        workspace = await fetch_workspace_settings(conn, tenant_id)
        if not workspace.get("assistant_enabled"):
            raise ProblemException(
                403,
                "ai-assistant-disabled",
                "The AI assistant is not enabled in this workspace",
            )
        user_settings = await get_user_settings(conn, tenant_id, principal.user_id)
        if user_settings.get("assistant_opt_out"):
            raise ProblemException(
                403,
                "ai-assistant-opted-out",
                "You have opted out of the AI assistant",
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
        recent = await svc.count_recent_streams(
            conn, tenant_id, principal.user_id, window_seconds=60
        )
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
        if payload.thread_id is not None:
            await svc.fetch_thread(conn, tenant_id, principal.user_id, payload.thread_id)
            if payload.mode == "chat":
                history = await svc.load_history(conn, tenant_id, payload.thread_id)
        budget = await budget_state(conn, tenant_id, principal.user_id)

    blocks = await svc.retrieve_context(
        request,
        principal,
        tenant_id,
        mode=payload.mode,
        question=payload.question,
        document_id=payload.document_id,
        selection=payload.selection,
    )
    target_title = blocks[0]["title"] if blocks else None
    messages, stored = svc.build_messages(
        mode=payload.mode,
        blocks=blocks,
        question=payload.question,
        history=history,
        target_title=target_title,
    )
    citations = svc.citations_public(blocks)
    request_id = new_uuid7()
    now = datetime.now(UTC)
    expires_at = now + timedelta(seconds=int(settings.ai_assistant_stream_ttl_seconds))
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        if payload.thread_id is not None:
            thread = await svc.fetch_thread(conn, tenant_id, principal.user_id, payload.thread_id)
            thread_id = thread["id"]
            if not (thread["title"] or "").strip():
                await conn.execute(
                    update(ai_threads)
                    .where(ai_threads.c.id == thread_id, ai_threads.c.tenant_id == tenant_id)
                    .values(title=stored[:80])
                )
            await conn.execute(
                update(ai_threads)
                .where(ai_threads.c.id == thread_id, ai_threads.c.tenant_id == tenant_id)
                .values(updated_at=func.now())
            )
        else:
            thread_id = new_uuid7()
            await conn.execute(
                insert(ai_threads).values(
                    id=thread_id,
                    tenant_id=tenant_id,
                    user_id=principal.user_id,
                    title=stored[:80],
                )
            )
        user_message_id = new_uuid7()
        await conn.execute(
            insert(ai_messages).values(
                id=user_message_id,
                tenant_id=tenant_id,
                thread_id=thread_id,
                user_id=principal.user_id,
                role="user",
                mode=payload.mode,
                content=stored,
                citations=citations,
            )
        )
        await conn.execute(
            insert(ai_stream_sessions).values(
                id=request_id,
                tenant_id=tenant_id,
                user_id=principal.user_id,
                thread_id=thread_id,
                user_message_id=user_message_id,
                provider=provider,
                model=model,
                reasoning_effort=reasoning,
                provider_config_id=credential["id"],
                credential_scope=scope,
                mode=payload.mode,
                citations=citations,
                prompt=messages,
                target_document_id=payload.document_id,
                status="pending",
                expires_at=expires_at,
            )
        )
    return AssistantContextResponse(
        request_id=request_id,
        thread_id=thread_id,
        user_message_id=user_message_id,
        mode=payload.mode,
        provider=provider,
        model=model,
        reasoning_effort=reasoning,
        citations=[CitationOut.model_validate(item) for item in citations],
        budget=budget,
    )


@internal_router.post("/tenants/{tenant_id}/stream/{request_id}")
async def stream_credentials(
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
                    select(ai_stream_sessions)
                    .where(
                        ai_stream_sessions.c.id == request_id,
                        ai_stream_sessions.c.tenant_id == tenant_id,
                    )
                    .with_for_update()
                )
            )
            .mappings()
            .first()
        )
        if session is None:
            raise ProblemException(404, "stream-not-found", "Assistant request not found")
        if session["completed_at"] is not None:
            raise ProblemException(409, "stream-completed", "Assistant request already completed")
        if session["consumed_at"] is not None or session["status"] != "pending":
            raise ProblemException(409, "stream-consumed", "Assistant request already streamed")
        if session["expires_at"] <= now:
            raise ProblemException(410, "stream-expired", "Assistant request expired")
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
            update(ai_stream_sessions)
            .where(
                ai_stream_sessions.c.id == request_id,
                ai_stream_sessions.c.tenant_id == tenant_id,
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
            "messages": session["prompt"],
            "mode": session["mode"],
            "max_output_tokens": int(settings.ai_assistant_max_output_tokens),
        }


@router.post("/assistant/complete", response_model=AssistantCompleteResponse)
async def complete_assistant(
    tenant_id: uuid.UUID,
    payload: AssistantCompleteRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> AssistantCompleteResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        session = (
            (
                await conn.execute(
                    select(ai_stream_sessions)
                    .where(
                        ai_stream_sessions.c.id == payload.request_id,
                        ai_stream_sessions.c.tenant_id == tenant_id,
                        ai_stream_sessions.c.user_id == principal.user_id,
                    )
                    .with_for_update()
                )
            )
            .mappings()
            .first()
        )
        if session is None:
            raise ProblemException(404, "stream-not-found", "Assistant request not found")
        if session["completed_at"] is not None:
            message = None
            if session.get("assistant_message_id"):
                message = (
                    (
                        await conn.execute(
                            select(ai_messages).where(
                                ai_messages.c.id == session["assistant_message_id"],
                                ai_messages.c.tenant_id == tenant_id,
                            )
                        )
                    )
                    .mappings()
                    .first()
                )
            actions = await svc.list_thread_actions(conn, tenant_id, session["thread_id"])
            return AssistantCompleteResponse(
                message_id=message["id"] if message else None,
                thread_id=session["thread_id"],
                usage_id=message.get("usage_id") if message else None,
                content=message["content"] if message else "",
                citations=[
                    CitationOut.model_validate(item)
                    for item in ((message["citations"] if message else []) or [])
                ],
                pending_actions=[PendingActionOut.model_validate(item) for item in actions],
            )

        status = payload.status
        if status == "ok" or payload.usage_reported:
            input_tokens, output_tokens, estimated = svc.estimate_completion_tokens(
                dict(session),
                payload.text,
                reported=payload.usage_reported,
                input_tokens=payload.input_tokens,
                output_tokens=payload.output_tokens,
            )
        else:
            # Failed or cancelled streams with no provider usage are not billed.
            input_tokens, output_tokens, estimated = 0, 0, False
        usage_id = await svc.record_assistant_usage(
            conn,
            session=dict(session),
            tenant_id=tenant_id,
            user_id=principal.user_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_input_tokens=payload.cached_input_tokens if payload.usage_reported else 0,
            reasoning_tokens=payload.reasoning_tokens if payload.usage_reported else 0,
            estimated=estimated,
            status=status,
            latency_ms=payload.latency_ms,
        )
        message_id: uuid.UUID | None = None
        display = ""
        actions: list[dict[str, Any]] = []
        if status == "ok":
            mode = session["mode"]
            suggestions: dict[str, Any] | None = None
            action_payload: dict[str, Any] | None = None
            if mode == "suggest":
                suggestions, display = svc.parse_suggestions(payload.text)
            elif mode == "chat":
                action_payload, display = svc.parse_action(
                    payload.text,
                    mode=mode,
                    default_document_id=session.get("target_document_id"),
                )
            else:
                display = payload.text
            if mode == "suggest" and suggestions:
                target_id = session.get("target_document_id")
                if target_id is not None:
                    built = await svc.preview_suggestions_action(
                        conn, tenant_id, target_id, suggestions
                    )
                    if built is not None:
                        action_payload_row, preview = built
                        actions.append(
                            await svc.insert_pending_action(
                                conn,
                                tenant_id=tenant_id,
                                thread_id=session["thread_id"],
                                user_id=principal.user_id,
                                action_type="apply_suggestions",
                                target_document_id=target_id,
                                payload=action_payload_row,
                                preview=preview,
                            )
                        )
            elif action_payload:
                built_action = await svc.preview_action(
                    conn,
                    tenant_id,
                    action_payload,
                    default_document_id=session.get("target_document_id"),
                )
                if built_action is not None:
                    payload_clean, preview, target_id = built_action
                    actions.append(
                        await svc.insert_pending_action(
                            conn,
                            tenant_id=tenant_id,
                            thread_id=session["thread_id"],
                            user_id=principal.user_id,
                            action_type=payload_clean["action_type"],
                            target_document_id=target_id,
                            payload=payload_clean,
                            preview=preview,
                        )
                    )
            message_id = new_uuid7()
            await conn.execute(
                insert(ai_messages).values(
                    id=message_id,
                    tenant_id=tenant_id,
                    thread_id=session["thread_id"],
                    user_id=principal.user_id,
                    role="assistant",
                    mode=mode,
                    content=display,
                    citations=session.get("citations") or [],
                    provider=session["provider"],
                    model=session["model"],
                    reasoning_effort=session["reasoning_effort"],
                    usage_id=usage_id,
                )
            )
            await conn.execute(
                update(ai_threads)
                .where(
                    ai_threads.c.id == session["thread_id"],
                    ai_threads.c.tenant_id == tenant_id,
                )
                .values(updated_at=func.now())
            )
        await conn.execute(
            update(ai_stream_sessions)
            .where(
                ai_stream_sessions.c.id == session["id"],
                ai_stream_sessions.c.tenant_id == tenant_id,
            )
            .values(
                completed_at=func.now(),
                status=status,
                assistant_message_id=message_id,
            )
        )
    return AssistantCompleteResponse(
        message_id=message_id,
        thread_id=session["thread_id"],
        usage_id=usage_id,
        content=display,
        citations=[
            CitationOut.model_validate(item)
            for item in (session.get("citations") or [])
        ],
        pending_actions=[
            PendingActionOut.model_validate(svc.action_public(row)) for row in actions
        ],
    )


async def _lock_action(
    conn: Any, tenant_id: uuid.UUID, user_id: uuid.UUID, action_id: uuid.UUID
) -> Any:
    row = (
        (
            await conn.execute(
                select(ai_pending_actions)
                .where(
                    ai_pending_actions.c.id == action_id,
                    ai_pending_actions.c.tenant_id == tenant_id,
                    ai_pending_actions.c.user_id == user_id,
                )
                .with_for_update()
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise ProblemException(404, "action-not-found", "Action not found")
    return row


@router.post("/actions/{action_id}/confirm", response_model=ActionResolutionResponse)
async def confirm_action(
    tenant_id: uuid.UUID,
    action_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> ActionResolutionResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = await _lock_action(conn, tenant_id, principal.user_id, action_id)
        if row["status"] != "pending":
            raise ProblemException(409, "action-already-resolved", "Action is no longer pending")
        payload = row.get("payload") or {}
        document_id: uuid.UUID
        if row["action_type"] == "create_note":
            document_id = await svc.create_note_from_text(
                conn,
                tenant_id=tenant_id,
                user_id=principal.user_id,
                title=str(payload.get("title") or ""),
                content_text=str(payload.get("content_text") or ""),
            )
        elif row["action_type"] == "update_note":
            target = row.get("target_document_id")
            if target is None and payload.get("document_id"):
                target = uuid.UUID(str(payload["document_id"]))
            if target is None:
                raise ProblemException(422, "invalid-action", "Action has no target note")
            document_id = await svc.update_note_from_action(
                conn,
                tenant_id=tenant_id,
                user_id=principal.user_id,
                document_id=target,
                title=payload.get("title"),
                content_text=payload.get("content_text"),
            )
        elif row["action_type"] == "apply_suggestions":
            target = row.get("target_document_id")
            if target is None:
                raise ProblemException(422, "invalid-action", "Action has no target note")
            document_id = await svc.apply_suggestions_to_note(
                conn,
                tenant_id=tenant_id,
                user_id=principal.user_id,
                document_id=target,
                payload=payload,
            )
        else:
            raise ProblemException(422, "invalid-action", "Unknown action type")
        updated = (
            (
                await conn.execute(
                    update(ai_pending_actions)
                    .where(
                        ai_pending_actions.c.id == action_id,
                        ai_pending_actions.c.tenant_id == tenant_id,
                    )
                    .values(
                        status="applied",
                        result_document_id=document_id,
                        resolved_at=func.now(),
                    )
                    .returning(ai_pending_actions)
                )
            )
            .mappings()
            .one()
        )
    public = svc.action_public(updated)
    return ActionResolutionResponse(
        action=PendingActionOut.model_validate(public),
        result_document_id=document_id,
    )


@router.post("/actions/{action_id}/cancel", response_model=ActionResolutionResponse)
async def cancel_action(
    tenant_id: uuid.UUID,
    action_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> ActionResolutionResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = await _lock_action(conn, tenant_id, principal.user_id, action_id)
        if row["status"] != "pending":
            raise ProblemException(409, "action-already-resolved", "Action is no longer pending")
        updated = (
            (
                await conn.execute(
                    update(ai_pending_actions)
                    .where(
                        ai_pending_actions.c.id == action_id,
                        ai_pending_actions.c.tenant_id == tenant_id,
                    )
                    .values(status="cancelled", resolved_at=func.now())
                    .returning(ai_pending_actions)
                )
            )
            .mappings()
            .one()
        )
    return ActionResolutionResponse(
        action=PendingActionOut.model_validate(svc.action_public(updated)),
        result_document_id=None,
    )
