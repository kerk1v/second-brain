from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, insert, or_, select, update

from app.accounts.admin import require_operator
from app.accounts.audit import record_audit
from app.auth.dependencies import get_engine
from app.auth.principal import Principal
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import break_glass_grants, documents, memberships, tenants, users
from app.tenancy import operator_transaction

router = APIRouter(prefix="/v1/admin/break-glass", tags=["break-glass"])


class GrantCreate(BaseModel):
    user_id: uuid.UUID
    reason: str = Field(min_length=10, max_length=1000)
    minutes: int = Field(default=60, ge=5, le=240)


class GrantOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    user_email: str = ""
    user_name: str = ""
    operator_user_id: uuid.UUID
    operator_email: str = ""
    reason: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    last_used_at: datetime | None = None
    active: bool = False


class GrantList(BaseModel):
    items: list[GrantOut]


class BreakGlassDocumentSummary(BaseModel):
    id: uuid.UUID
    title: str
    version: int
    updated_at: datetime
    workspace_id: uuid.UUID | None = None
    workspace_name: str = ""


class BreakGlassDocumentList(BaseModel):
    grant: GrantOut
    items: list[BreakGlassDocumentSummary]


class BreakGlassDocumentDetail(BaseModel):
    grant: GrantOut
    id: uuid.UUID
    title: str
    plaintext: str
    content: dict[str, Any]
    version: int
    updated_at: datetime
    created_at: datetime


def _grant_out(row: Any, *, caller_id: uuid.UUID | None = None) -> GrantOut:
    now = datetime.now(UTC)
    active = (
        row.get("revoked_at") is None
        and row["expires_at"] > now
        and (caller_id is None or row["operator_user_id"] == caller_id)
    )
    return GrantOut(
        id=row["id"],
        user_id=row["user_id"],
        user_email=row.get("user_email") or "",
        user_name=row.get("user_name") or "",
        operator_user_id=row["operator_user_id"],
        operator_email=row.get("operator_email") or "",
        reason=row["reason"],
        created_at=row["created_at"],
        expires_at=row["expires_at"],
        revoked_at=row.get("revoked_at"),
        last_used_at=row.get("last_used_at"),
        active=active,
    )


def _grant_select():  # noqa: ANN202
    target_user = users.alias("target_user")
    operator_user = users.alias("operator_user")
    return (
        select(
            break_glass_grants,
            target_user.c.email.label("user_email"),
            target_user.c.display_name.label("user_name"),
            operator_user.c.email.label("operator_email"),
        )
        .select_from(
            break_glass_grants.join(target_user, break_glass_grants.c.user_id == target_user.c.id)
            .join(operator_user, break_glass_grants.c.operator_user_id == operator_user.c.id)
        )
    )


async def _fetch_grant(conn, grant_id: uuid.UUID) -> Any:  # noqa: ANN001
    row = (
        (await conn.execute(_grant_select().where(break_glass_grants.c.id == grant_id)))
        .mappings()
        .first()
    )
    if row is None:
        raise ProblemException(404, "grant-not-found", "Break-glass grant not found")
    return row


async def _require_active_grant(
    conn, grant_id: uuid.UUID, principal: Principal
) -> Any:  # noqa: ANN001
    row = await _fetch_grant(conn, grant_id)
    if row["operator_user_id"] != principal.user_id:
        raise ProblemException(404, "grant-not-found", "Break-glass grant not found")
    now = datetime.now(UTC)
    if row.get("revoked_at") is not None:
        raise ProblemException(410, "grant-revoked", "This break-glass grant was revoked")
    if row["expires_at"] <= now:
        raise ProblemException(410, "grant-expired", "This break-glass grant has expired")
    return row


def _user_documents_where(user_id: uuid.UUID):  # noqa: ANN202
    """Documents belonging to a user: authored by them or in workspaces they own."""
    owned_workspace = select(memberships.c.tenant_id).where(
        memberships.c.user_id == user_id,
        memberships.c.role == "owner",
        memberships.c.status == "active",
    )
    return (
        documents.c.deleted_at.is_(None),
        or_(documents.c.created_by == user_id, documents.c.tenant_id.in_(owned_workspace)),
    )


@router.get("", response_model=GrantList)
async def list_grants(
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> GrantList:
    engine = get_engine(request)
    async with operator_transaction(engine, principal.user_id) as conn:
        rows = (
            (
                await conn.execute(
                    _grant_select()
                    .order_by(break_glass_grants.c.created_at.desc())
                    .limit(100)
                )
            )
            .mappings()
            .all()
        )
    return GrantList(items=[_grant_out(row, caller_id=principal.user_id) for row in rows])


@router.post("", response_model=GrantOut, status_code=201)
async def create_grant(
    payload: GrantCreate,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> GrantOut:
    engine = get_engine(request)
    reason = " ".join(payload.reason.split()).strip()
    if len(reason) < 10:
        raise ProblemException(
            422, "validation-error", "Describe the support or abuse reason (at least 10 characters)"
        )
    grant_id = new_uuid7()
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=payload.minutes)
    async with operator_transaction(engine, principal.user_id) as conn:
        target = (
            await conn.execute(
                select(users.c.id, users.c.email, users.c.display_name).where(
                    users.c.id == payload.user_id,
                    users.c.deleted_at.is_(None),
                )
            )
        ).first()
        if target is None:
            raise ProblemException(404, "user-not-found", "User not found")
        await conn.execute(
            insert(break_glass_grants).values(
                id=grant_id,
                user_id=payload.user_id,
                operator_user_id=principal.user_id,
                reason=reason[:1000],
                created_at=now,
                expires_at=expires_at,
            )
        )
        await record_audit(
            conn,
            tenant_id=None,
            actor_user_id=principal.user_id,
            action="operator.break_glass_granted",
            target_type="break_glass_grant",
            target_id=str(grant_id),
            metadata={
                "user_id": str(payload.user_id),
                "user_email": target[1],
                "reason": reason[:200],
                "minutes": payload.minutes,
            },
        )
        row = await _fetch_grant(conn, grant_id)
    return _grant_out(row, caller_id=principal.user_id)


@router.post("/{grant_id}/revoke", response_model=GrantOut)
async def revoke_grant(
    grant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> GrantOut:
    engine = get_engine(request)
    async with operator_transaction(engine, principal.user_id) as conn:
        row = await _fetch_grant(conn, grant_id)
        if row["operator_user_id"] != principal.user_id and not row.get("revoked_at"):
            raise ProblemException(404, "grant-not-found", "Break-glass grant not found")
        if row.get("revoked_at") is None:
            await conn.execute(
                update(break_glass_grants)
                .where(break_glass_grants.c.id == grant_id)
                .values(revoked_at=func.now())
            )
            await record_audit(
                conn,
                tenant_id=None,
                actor_user_id=principal.user_id,
                action="operator.break_glass_revoked",
                target_type="break_glass_grant",
                target_id=str(grant_id),
                metadata={
                    "user_id": str(row["user_id"]),
                    "user_email": row.get("user_email") or "",
                },
            )
        refreshed = await _fetch_grant(conn, grant_id)
    return _grant_out(refreshed, caller_id=principal.user_id)


@router.get("/{grant_id}/documents", response_model=BreakGlassDocumentList)
async def list_grant_documents(
    grant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> BreakGlassDocumentList:
    engine = get_engine(request)
    async with operator_transaction(engine, principal.user_id) as conn:
        grant = await _require_active_grant(conn, grant_id, principal)
        rows = (
            (
                await conn.execute(
                    select(
                        documents.c.id,
                        documents.c.title,
                        documents.c.version,
                        documents.c.updated_at,
                        documents.c.tenant_id,
                        tenants.c.name.label("workspace_name"),
                    )
                    .select_from(documents.join(tenants, documents.c.tenant_id == tenants.c.id))
                    .where(*_user_documents_where(grant["user_id"]))
                    .order_by(documents.c.updated_at.desc())
                    .limit(100)
                )
            )
            .mappings()
            .all()
        )
        await conn.execute(
            update(break_glass_grants)
            .where(break_glass_grants.c.id == grant_id)
            .values(last_used_at=func.now())
        )
        await record_audit(
            conn,
            tenant_id=None,
            actor_user_id=principal.user_id,
            action="operator.break_glass_read",
            target_type="break_glass_grant",
            target_id=str(grant_id),
            metadata={
                "operation": "list_documents",
                "count": len(rows),
                "user_id": str(grant["user_id"]),
            },
        )
    return BreakGlassDocumentList(
        grant=_grant_out(grant, caller_id=principal.user_id),
        items=[
            BreakGlassDocumentSummary(
                id=row["id"],
                title=row["title"],
                version=row["version"],
                updated_at=row["updated_at"],
                workspace_id=row["tenant_id"],
                workspace_name=row.get("workspace_name") or "",
            )
            for row in rows
        ],
    )


@router.get(
    "/{grant_id}/documents/{document_id}", response_model=BreakGlassDocumentDetail
)
async def read_grant_document(
    grant_id: uuid.UUID,
    document_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> BreakGlassDocumentDetail:
    engine = get_engine(request)
    async with operator_transaction(engine, principal.user_id) as conn:
        grant = await _require_active_grant(conn, grant_id, principal)
        row = (
            (
                await conn.execute(
                    select(documents).where(
                        documents.c.id == document_id,
                        *_user_documents_where(grant["user_id"]),
                    )
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            raise ProblemException(404, "document-not-found", "Document not found")
        await conn.execute(
            update(break_glass_grants)
            .where(break_glass_grants.c.id == grant_id)
            .values(last_used_at=func.now())
        )
        await record_audit(
            conn,
            tenant_id=row["tenant_id"],
            actor_user_id=principal.user_id,
            action="operator.break_glass_read",
            target_type="document",
            target_id=str(document_id),
            metadata={
                "operation": "read_document",
                "grant_id": str(grant_id),
                "user_id": str(grant["user_id"]),
                "reason": grant["reason"][:200],
            },
        )
    return BreakGlassDocumentDetail(
        grant=_grant_out(grant, caller_id=principal.user_id),
        id=row["id"],
        title=row["title"],
        plaintext=row["plaintext"] or "",
        content=row["content"] if isinstance(row["content"], dict) else {},
        version=row["version"],
        updated_at=row["updated_at"],
        created_at=row["created_at"],
    )
