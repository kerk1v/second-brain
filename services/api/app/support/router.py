from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, insert, select, update

from app.accounts.admin import require_operator
from app.accounts.audit import record_audit
from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import support_messages, support_tickets, tenants, users
from app.tenancy import operator_transaction, tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/support", tags=["support"])
admin_router = APIRouter(prefix="/v1/admin/support", tags=["support-admin"])


class TicketCreate(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10_000)


class MessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=10_000)


class SupportMessageOut(BaseModel):
    id: uuid.UUID
    author_role: str
    author_user_id: uuid.UUID
    author_name: str = ""
    body: str
    created_at: datetime


class SupportTicketSummary(BaseModel):
    id: uuid.UUID
    subject: str
    status: str
    created_at: datetime
    updated_at: datetime
    message_count: int = 0
    user_email: str | None = None
    user_id: uuid.UUID | None = None
    tenant_id: uuid.UUID | None = None
    tenant_name: str | None = None


class SupportTicketList(BaseModel):
    items: list[SupportTicketSummary]


class SupportTicketDetail(BaseModel):
    ticket: SupportTicketSummary
    messages: list[SupportMessageOut]


def _clean(value: str, limit: int) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ProblemException(422, "validation-error", "This field cannot be empty")
    return cleaned[:limit]


async def _summary_maps(conn, ticket_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:  # noqa: ANN001
    if not ticket_ids:
        return {}
    rows = (
        await conn.execute(
            select(support_messages.c.ticket_id, func.count())
            .where(support_messages.c.ticket_id.in_(ticket_ids))
            .group_by(support_messages.c.ticket_id)
        )
    ).all()
    return {row[0]: int(row[1] or 0) for row in rows}


async def _load_ticket(
    conn, tenant_id: uuid.UUID, ticket_id: uuid.UUID, *, user_id: uuid.UUID | None
) -> Any:  # noqa: ANN001
    stmt = select(support_tickets).where(
        support_tickets.c.id == ticket_id,
        support_tickets.c.tenant_id == tenant_id,
    )
    if user_id is not None:
        stmt = stmt.where(support_tickets.c.user_id == user_id)
    row = (await conn.execute(stmt)).mappings().first()
    if row is None:
        raise ProblemException(404, "ticket-not-found", "Support ticket not found")
    return row


async def _messages_for(conn, tenant_id: uuid.UUID, ticket_id: uuid.UUID) -> list[dict[str, Any]]:  # noqa: ANN001
    rows = (
        (
            await conn.execute(
                select(
                    support_messages.c.id,
                    support_messages.c.author_role,
                    support_messages.c.author_user_id,
                    support_messages.c.body,
                    support_messages.c.created_at,
                    users.c.display_name,
                    users.c.email,
                )
                .select_from(
                    support_messages.join(users, support_messages.c.author_user_id == users.c.id)
                )
                .where(
                    support_messages.c.tenant_id == tenant_id,
                    support_messages.c.ticket_id == ticket_id,
                )
                .order_by(support_messages.c.created_at, support_messages.c.id)
            )
        )
        .mappings()
        .all()
    )
    return [
        {
            "id": row["id"],
            "author_role": row["author_role"],
            "author_user_id": row["author_user_id"],
            "author_name": (row["display_name"] or row["email"] or "Support")
            if row["author_role"] == "support"
            else row["display_name"],
            "body": row["body"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]


@router.get("/tickets", response_model=SupportTicketList)
async def list_my_tickets(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> SupportTicketList:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        rows = (
            (
                await conn.execute(
                    select(support_tickets)
                    .where(
                        support_tickets.c.tenant_id == tenant_id,
                        support_tickets.c.user_id == principal.user_id,
                    )
                    .order_by(support_tickets.c.updated_at.desc())
                )
            )
            .mappings()
            .all()
        )
        counts = await _summary_maps(conn, [row["id"] for row in rows])
    return SupportTicketList(
        items=[
            SupportTicketSummary(
                id=row["id"],
                subject=row["subject"],
                status=row["status"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                message_count=counts.get(row["id"], 0),
            )
            for row in rows
        ]
    )


@router.post("/tickets", response_model=SupportTicketDetail, status_code=201)
async def create_ticket(
    tenant_id: uuid.UUID,
    payload: TicketCreate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> SupportTicketDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    subject = _clean(payload.subject, 200)
    body = _clean(payload.body, 10_000)
    ticket_id = new_uuid7()
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    insert(support_tickets)
                    .values(
                        id=ticket_id,
                        tenant_id=tenant_id,
                        user_id=principal.user_id,
                        subject=subject,
                        status="open",
                    )
                    .returning(support_tickets)
                )
            )
            .mappings()
            .one()
        )
        await conn.execute(
            insert(support_messages).values(
                id=new_uuid7(),
                tenant_id=tenant_id,
                ticket_id=ticket_id,
                author_user_id=principal.user_id,
                author_role="user",
                body=body,
            )
        )
        await record_audit(
            conn,
            tenant_id=tenant_id,
            actor_user_id=principal.user_id,
            action="support.ticket_created",
            target_type="support_ticket",
            target_id=str(ticket_id),
        )
        messages = await _messages_for(conn, tenant_id, ticket_id)
    return SupportTicketDetail(
        ticket=SupportTicketSummary(
            id=row["id"],
            subject=row["subject"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            message_count=len(messages),
        ),
        messages=[SupportMessageOut.model_validate(item) for item in messages],
    )


@router.get("/tickets/{ticket_id}", response_model=SupportTicketDetail)
async def get_my_ticket(
    tenant_id: uuid.UUID,
    ticket_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> SupportTicketDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = await _load_ticket(conn, tenant_id, ticket_id, user_id=principal.user_id)
        messages = await _messages_for(conn, tenant_id, ticket_id)
    return SupportTicketDetail(
        ticket=SupportTicketSummary(
            id=row["id"],
            subject=row["subject"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            message_count=len(messages),
        ),
        messages=[SupportMessageOut.model_validate(item) for item in messages],
    )


@router.post("/tickets/{ticket_id}/messages", response_model=SupportTicketDetail)
async def reply_to_my_ticket(
    tenant_id: uuid.UUID,
    ticket_id: uuid.UUID,
    payload: MessageCreate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> SupportTicketDetail:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    body = _clean(payload.body, 10_000)
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = await _load_ticket(conn, tenant_id, ticket_id, user_id=principal.user_id)
        if row["status"] == "closed":
            raise ProblemException(
                409, "ticket-closed", "This ticket is closed. Open a new one to continue."
            )
        await conn.execute(
            insert(support_messages).values(
                id=new_uuid7(),
                tenant_id=tenant_id,
                ticket_id=ticket_id,
                author_user_id=principal.user_id,
                author_role="user",
                body=body,
            )
        )
        await conn.execute(
            update(support_tickets)
            .where(
                support_tickets.c.id == ticket_id,
                support_tickets.c.tenant_id == tenant_id,
            )
            .values(status="open", updated_at=func.now())
        )
        await record_audit(
            conn,
            tenant_id=tenant_id,
            actor_user_id=principal.user_id,
            action="support.ticket_replied",
            target_type="support_ticket",
            target_id=str(ticket_id),
        )
        messages = await _messages_for(conn, tenant_id, ticket_id)
        refreshed = await _load_ticket(conn, tenant_id, ticket_id, user_id=principal.user_id)
    return SupportTicketDetail(
        ticket=SupportTicketSummary(
            id=refreshed["id"],
            subject=refreshed["subject"],
            status=refreshed["status"],
            created_at=refreshed["created_at"],
            updated_at=refreshed["updated_at"],
            message_count=len(messages),
        ),
        messages=[SupportMessageOut.model_validate(item) for item in messages],
    )


# ---- operator endpoints -------------------------------------------------


async def _admin_ticket_detail(conn, ticket_id: uuid.UUID) -> SupportTicketDetail:  # noqa: ANN001
    row = (
        (
            await conn.execute(
                select(
                    support_tickets,
                    users.c.email,
                    users.c.display_name,
                    tenants.c.name.label("tenant_name"),
                )
                .select_from(
                    support_tickets.join(users, support_tickets.c.user_id == users.c.id).join(
                        tenants, support_tickets.c.tenant_id == tenants.c.id
                    )
                )
                .where(support_tickets.c.id == ticket_id)
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise ProblemException(404, "ticket-not-found", "Support ticket not found")
    messages = await _messages_for(conn, row["tenant_id"], ticket_id)
    return SupportTicketDetail(
        ticket=SupportTicketSummary(
            id=row["id"],
            subject=row["subject"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            message_count=len(messages),
            user_email=row["email"],
            user_id=row["user_id"],
            tenant_id=row["tenant_id"],
            tenant_name=row["tenant_name"],
        ),
        messages=[SupportMessageOut.model_validate(item) for item in messages],
    )


@admin_router.get("/tickets", response_model=SupportTicketList)
async def admin_list_tickets(
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
    status: Annotated[Literal["all", "open", "answered", "closed"], Query()] = "all",
) -> SupportTicketList:
    engine = get_engine(request)
    async with operator_transaction(engine, principal.user_id) as conn:
        stmt = (
            select(
                support_tickets,
                users.c.email,
                tenants.c.name.label("tenant_name"),
            )
            .select_from(
                support_tickets.join(users, support_tickets.c.user_id == users.c.id).join(
                    tenants, support_tickets.c.tenant_id == tenants.c.id
                )
            )
            .order_by(support_tickets.c.updated_at.desc())
        )
        if status != "all":
            stmt = stmt.where(support_tickets.c.status == status)
        rows = (await conn.execute(stmt)).mappings().all()
        counts = await _summary_maps(conn, [row["id"] for row in rows])
    return SupportTicketList(
        items=[
            SupportTicketSummary(
                id=row["id"],
                subject=row["subject"],
                status=row["status"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                message_count=counts.get(row["id"], 0),
                user_email=row["email"],
                user_id=row["user_id"],
                tenant_id=row["tenant_id"],
                tenant_name=row["tenant_name"],
            )
            for row in rows
        ]
    )


@admin_router.get("/tickets/{ticket_id}", response_model=SupportTicketDetail)
async def admin_get_ticket(
    ticket_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> SupportTicketDetail:
    engine = get_engine(request)
    async with operator_transaction(engine, principal.user_id) as conn:
        return await _admin_ticket_detail(conn, ticket_id)


@admin_router.post("/tickets/{ticket_id}/replies", response_model=SupportTicketDetail)
async def admin_reply_ticket(
    ticket_id: uuid.UUID,
    payload: MessageCreate,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> SupportTicketDetail:
    engine = get_engine(request)
    body = _clean(payload.body, 10_000)
    async with operator_transaction(engine, principal.user_id) as conn:
        row = (
            (await conn.execute(select(support_tickets).where(support_tickets.c.id == ticket_id)))
            .mappings()
            .first()
        )
        if row is None:
            raise ProblemException(404, "ticket-not-found", "Support ticket not found")
        if row["status"] == "closed":
            raise ProblemException(409, "ticket-closed", "This ticket is closed")
        await conn.execute(
            insert(support_messages).values(
                id=new_uuid7(),
                tenant_id=row["tenant_id"],
                ticket_id=ticket_id,
                author_user_id=principal.user_id,
                author_role="support",
                body=body,
            )
        )
        await conn.execute(
            update(support_tickets)
            .where(support_tickets.c.id == ticket_id)
            .values(status="answered", updated_at=func.now())
        )
        await record_audit(
            conn,
            tenant_id=row["tenant_id"],
            actor_user_id=principal.user_id,
            action="support.ticket_replied",
            target_type="support_ticket",
            target_id=str(ticket_id),
            metadata={"role": "support"},
        )
        return await _admin_ticket_detail(conn, ticket_id)


@admin_router.post("/tickets/{ticket_id}/close", response_model=SupportTicketDetail)
async def admin_close_ticket(
    ticket_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(require_operator)],
) -> SupportTicketDetail:
    engine = get_engine(request)
    async with operator_transaction(engine, principal.user_id) as conn:
        row = (
            (await conn.execute(select(support_tickets).where(support_tickets.c.id == ticket_id)))
            .mappings()
            .first()
        )
        if row is None:
            raise ProblemException(404, "ticket-not-found", "Support ticket not found")
        await conn.execute(
            update(support_tickets)
            .where(support_tickets.c.id == ticket_id)
            .values(status="closed", updated_at=func.now())
        )
        await record_audit(
            conn,
            tenant_id=row["tenant_id"],
            actor_user_id=principal.user_id,
            action="support.ticket_closed",
            target_type="support_ticket",
            target_id=str(ticket_id),
        )
        return await _admin_ticket_detail(conn, ticket_id)
