from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.documents.content import normalize_content
from app.documents.schemas import DocumentContent
from app.errors import ProblemException
from app.models import documents, realtime_document_states
from app.realtime.snapshots import persist_realtime_snapshot
from app.realtime.tokens import (
    create_realtime_token,
    realtime_configured,
    room_name,
    user_color,
)
from app.tenancy import tenant_transaction

user_router = APIRouter(
    prefix="/v1/workspaces/{tenant_id}/documents/{document_id}",
    tags=["realtime"],
)
service_router = APIRouter(prefix="/v1/realtime", tags=["realtime"])


class RealtimeUser(BaseModel):
    id: uuid.UUID
    name: str
    color: str


class RealtimeTokenResponse(BaseModel):
    token: str
    room: str
    url: str
    expires_in: int
    readonly: bool
    user: RealtimeUser


class UserSnapshotRequest(BaseModel):
    doc: dict[str, Any] | None = None
    blocks: list[dict[str, Any]] | None = Field(default=None, max_length=10000)
    snapshot_id: str | None = Field(default=None, max_length=100)

    def validated_content(self) -> dict[str, Any]:
        if self.doc is not None:
            content = DocumentContent.model_validate({"schema_version": 2, "doc": self.doc})
            return content.normalized()
        if self.blocks is not None:
            content = DocumentContent.model_validate({"schema_version": 1, "blocks": self.blocks})
            return content.normalized()
        raise ValueError("doc is required")


class ServiceSnapshotRequest(BaseModel):
    tenant_id: uuid.UUID
    document_id: uuid.UUID
    snapshot_id: str = Field(min_length=1, max_length=100)
    doc: dict[str, Any] | None = None
    blocks: list[dict[str, Any]] | None = Field(default=None, max_length=10000)
    state: str | None = Field(default=None, max_length=5_000_000)

    def validated_content(self) -> dict[str, Any]:
        if self.doc is not None:
            content = DocumentContent.model_validate({"schema_version": 2, "doc": self.doc})
            return content.normalized()
        if self.blocks is not None:
            content = DocumentContent.model_validate({"schema_version": 1, "blocks": self.blocks})
            return content.normalized()
        raise ValueError("doc is required")

    def state_bytes(self) -> bytes | None:
        if self.state is None:
            return None
        try:
            return base64.b64decode(self.state, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("Invalid Yjs state encoding") from exc


@user_router.post("/realtime-token", response_model=RealtimeTokenResponse)
async def issue_realtime_token(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> RealtimeTokenResponse:
    settings = request.app.state.settings
    if not realtime_configured(settings):
        raise ProblemException(
            503,
            "realtime-not-configured",
            "Realtime collaboration is not configured",
        )
    engine = get_engine(request)
    role = await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        exists = (
            await conn.execute(
                select(documents.c.id).where(
                    documents.c.id == document_id,
                    documents.c.tenant_id == tenant_id,
                    documents.c.deleted_at.is_(None),
                )
            )
        ).first()
    if exists is None:
        raise ProblemException(404, "document-not-found", "Document not found")
    readonly = role == "viewer"
    token, ttl = create_realtime_token(
        settings,
        principal=principal,
        tenant_id=tenant_id,
        document_id=document_id,
        readonly=readonly,
    )
    return RealtimeTokenResponse(
        token=token,
        room=room_name(tenant_id, document_id),
        url=settings.realtime_url or "",
        expires_in=ttl,
        readonly=readonly,
        user=RealtimeUser(
            id=principal.user_id,
            name=principal.display_name or principal.email,
            color=user_color(principal.user_id),
        ),
    )


@user_router.post("/realtime-snapshot")
async def snapshot_document(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    payload: UserSnapshotRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> dict[str, Any]:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    try:
        content = payload.validated_content()
    except ValidationError as exc:
        raise ProblemException(422, "validation-error", "Invalid snapshot payload") from exc
    snapshot_id = payload.snapshot_id or uuid.uuid4().hex
    return await persist_realtime_snapshot(
        engine,
        tenant_id=tenant_id,
        document_id=document_id,
        content=content,
        snapshot_id=snapshot_id,
        actor_user_id=principal.user_id,
    )


def _verify_signature(secret: str, raw_body: bytes, provided: str | None) -> None:
    if not provided:
        raise ProblemException(401, "invalid-signature", "Missing signature")
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, provided):
        raise ProblemException(401, "invalid-signature", "Invalid signature")


def _verify_service_token(settings, provided: str | None) -> None:
    if not realtime_configured(settings):
        raise ProblemException(
            503,
            "realtime-not-configured",
            "Realtime collaboration is not configured",
        )
    if not provided or not hmac.compare_digest(provided, settings.realtime_secret or ""):
        raise ProblemException(401, "unauthorized", "Invalid realtime service token")


@service_router.post("/snapshot")
async def service_snapshot(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    if not realtime_configured(settings):
        raise ProblemException(
            503,
            "realtime-not-configured",
            "Realtime collaboration is not configured",
        )
    raw_body = await request.body()
    _verify_signature(
        settings.realtime_secret or "",
        raw_body,
        request.headers.get("x-realtime-signature"),
    )
    try:
        payload = ServiceSnapshotRequest.model_validate_json(raw_body)
        content = payload.validated_content()
        state_bytes = payload.state_bytes()
    except (ValidationError, json.JSONDecodeError, ValueError) as exc:
        raise ProblemException(422, "validation-error", "Invalid snapshot payload") from exc
    engine = get_engine(request)
    return await persist_realtime_snapshot(
        engine,
        tenant_id=payload.tenant_id,
        document_id=payload.document_id,
        content=content,
        snapshot_id=payload.snapshot_id,
        state_bytes=state_bytes,
    )


@service_router.get("/documents/{tenant_id}/{document_id}")
async def service_load_document(
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
) -> dict[str, Any]:
    settings = request.app.state.settings
    _verify_service_token(settings, request.headers.get("x-realtime-token"))
    engine = get_engine(request)
    async with tenant_transaction(engine, tenant_id, uuid.UUID(int=0)) as conn:
        row = (
            (
                await conn.execute(
                    select(documents.c.title, documents.c.content).where(
                        documents.c.id == document_id,
                        documents.c.tenant_id == tenant_id,
                        documents.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
        state_row = (
            await conn.execute(
                select(realtime_document_states.c.state).where(
                    realtime_document_states.c.tenant_id == tenant_id,
                    realtime_document_states.c.document_id == document_id,
                )
            )
        ).scalar_one_or_none()
    if row is None:
        raise ProblemException(404, "document-not-found", "Document not found")
    normalized = normalize_content(row["content"] if isinstance(row["content"], dict) else {})
    state_b64 = (
        base64.b64encode(bytes(state_row)).decode("ascii") if state_row is not None else None
    )
    return {
        "document_id": str(document_id),
        "title": row["title"],
        "doc": normalized["doc"],
        "state": state_b64,
    }
