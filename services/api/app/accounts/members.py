from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, insert, select, update

from app.accounts.audit import record_audit
from app.accounts.router import EMAIL_RE
from app.accounts.security import hash_token, new_token
from app.auth.dependencies import authorize_workspace, get_engine, get_principal, get_settings
from app.auth.principal import Principal
from app.billing.plans import ensure_can_add_member
from app.email.sender import send_email_safely
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import memberships, tenants, users, workspace_invitations
from app.tenancy import tenant_transaction

members_router = APIRouter(prefix="/v1/workspaces/{tenant_id}", tags=["members"])
invitations_router = APIRouter(prefix="/v1/invitations", tags=["invitations"])

INVITABLE_ROLES = ("admin", "member", "viewer")
ROLES = ("owner", "admin", "member", "viewer")


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    role: str
    status: str
    created_at: datetime


class InviteRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: Literal["admin", "member", "viewer"] = "member"


class InvitationOut(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    status: str
    expires_at: datetime
    created_at: datetime


class InvitationListResponse(BaseModel):
    items: list[InvitationOut]


class InvitationPublic(BaseModel):
    workspace_name: str
    email: str
    role: str
    expires_at: datetime


class MemberUpdate(BaseModel):
    role: Literal["owner", "admin", "member", "viewer"]


class InvitationAcceptResponse(BaseModel):
    tenant_id: uuid.UUID
    role: str


def _member_row(row) -> MemberOut:  # noqa: ANN001
    return MemberOut(
        user_id=row["user_id"],
        email=row["email"],
        display_name=row["display_name"],
        role=row["role"],
        status=row["status"],
        created_at=row["created_at"],
    )


def _invitation_row(row) -> InvitationOut:  # noqa: ANN001
    return InvitationOut(
        id=row["id"],
        email=row["email"],
        role=row["role"],
        status=row["status"],
        expires_at=row["expires_at"],
        created_at=row["created_at"],
    )


@members_router.get("/members", response_model=list[MemberOut])
async def list_members(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> list[MemberOut]:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        rows = (
            (
                await conn.execute(
                    select(
                        memberships.c.user_id,
                        memberships.c.role,
                        memberships.c.status,
                        memberships.c.created_at,
                        users.c.email,
                        users.c.display_name,
                    )
                    .select_from(
                        memberships.join(users, memberships.c.user_id == users.c.id)
                    )
                    .where(
                        memberships.c.tenant_id == tenant_id,
                        memberships.c.status != "removed",
                    )
                    .order_by(memberships.c.created_at, memberships.c.user_id)
                )
            )
            .mappings()
            .all()
        )
    return [_member_row(row) for row in rows]


@members_router.get("/invitations", response_model=InvitationListResponse)
async def list_invitations(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> InvitationListResponse:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "admin")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        rows = (
            (
                await conn.execute(
                    select(workspace_invitations)
                    .where(
                        workspace_invitations.c.tenant_id == tenant_id,
                        workspace_invitations.c.status == "pending",
                        workspace_invitations.c.expires_at > func.now(),
                    )
                    .order_by(workspace_invitations.c.created_at.desc())
                )
            )
            .mappings()
            .all()
        )
    return InvitationListResponse(items=[_invitation_row(row) for row in rows])


@members_router.post("/invitations", response_model=InvitationOut, status_code=201)
async def create_invitation(
    tenant_id: uuid.UUID,
    payload: InviteRequest,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> InvitationOut:
    settings = get_settings(request)
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "admin")
    email = payload.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise ProblemException(422, "validation-error", "A valid email is required")
    raw_token = new_token()
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        existing_member = (
            await conn.execute(
                select(memberships.c.user_id)
                .select_from(memberships.join(users, memberships.c.user_id == users.c.id))
                .where(
                    memberships.c.tenant_id == tenant_id,
                    memberships.c.status == "active",
                    func.lower(users.c.email) == email,
                )
            )
        ).first()
        if existing_member is not None:
            raise ProblemException(409, "already-member", "This person is already a member")
        await ensure_can_add_member(conn, tenant_id, include_invitations=True)
        await conn.execute(
            update(workspace_invitations)
            .where(
                workspace_invitations.c.tenant_id == tenant_id,
                workspace_invitations.c.email == email,
                workspace_invitations.c.status == "pending",
            )
            .values(status="revoked")
        )
        row = (
            (
                await conn.execute(
                    insert(workspace_invitations)
                    .values(
                        id=new_uuid7(),
                        tenant_id=tenant_id,
                        email=email,
                        role=payload.role,
                        token_hash=hash_token(raw_token),
                        invited_by=principal.user_id,
                        status="pending",
                        expires_at=datetime.now(UTC)
                        + timedelta(seconds=settings.invitation_ttl_seconds),
                    )
                    .returning(workspace_invitations)
                )
            )
            .mappings()
            .one()
        )
        workspace = (
            await conn.execute(select(tenants.c.name).where(tenants.c.id == tenant_id))
        ).scalar_one_or_none()
        await record_audit(
            conn,
            tenant_id=tenant_id,
            actor_user_id=principal.user_id,
            action="member.invited",
            target_type="invitation",
            target_id=str(row["id"]),
            metadata={"email": email, "role": payload.role},
        )
    link = f"{settings.app_base_url.rstrip('/')}/invite?token={raw_token}"
    await send_email_safely(
        request.app.state.email_sender,
        to=email,
        subject=f"You're invited to {workspace or 'a workspace'} on Second Brain",
        text=(
            f"{principal.display_name or principal.email} invited you to join "
            f"“{workspace or 'a workspace'}” on Second Brain as {payload.role}.\n\n"
            "Open this link to accept the invitation:\n"
            f"{link}\n\n"
            f"The invitation expires in {settings.invitation_ttl_seconds // 86400} days."
        ),
    )
    return _invitation_row(row)


@members_router.delete("/invitations/{invitation_id}", status_code=204)
async def revoke_invitation(
    tenant_id: uuid.UUID,
    invitation_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "admin")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    select(workspace_invitations).where(
                        workspace_invitations.c.id == invitation_id,
                        workspace_invitations.c.tenant_id == tenant_id,
                    )
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            raise ProblemException(404, "invitation-not-found", "Invitation not found")
        if row["status"] == "pending":
            await conn.execute(
                update(workspace_invitations)
                .where(
                    workspace_invitations.c.id == invitation_id,
                    workspace_invitations.c.tenant_id == tenant_id,
                )
                .values(status="revoked")
            )
            await record_audit(
                conn,
                tenant_id=tenant_id,
                actor_user_id=principal.user_id,
                action="invitation.revoked",
                target_type="invitation",
                target_id=str(invitation_id),
                metadata={"email": row["email"]},
            )
    return Response(status_code=204)


async def _count_owners(conn, tenant_id: uuid.UUID) -> int:  # noqa: ANN001
    value = (
        await conn.execute(
            select(func.count())
            .select_from(memberships)
            .where(
                memberships.c.tenant_id == tenant_id,
                memberships.c.role == "owner",
                memberships.c.status == "active",
            )
        )
    ).scalar_one()
    return int(value or 0)


@members_router.patch("/members/{user_id}", response_model=MemberOut)
async def update_member(
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: MemberUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> MemberOut:
    engine = get_engine(request)
    caller_role = await authorize_workspace(engine, principal, tenant_id, "admin")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        target = (
            (
                await conn.execute(
                    select(memberships).where(
                        memberships.c.tenant_id == tenant_id,
                        memberships.c.user_id == user_id,
                        memberships.c.status == "active",
                    )
                )
            )
            .mappings()
            .first()
        )
        if target is None:
            raise ProblemException(404, "member-not-found", "Member not found")
        if caller_role == "admin" and (
            target["role"] == "owner" or payload.role == "owner"
        ):
            raise ProblemException(
                403, "insufficient-role", "Only an owner can change owner roles"
            )
        if target["role"] == "owner" and payload.role != "owner":
            if await _count_owners(conn, tenant_id) <= 1:
                raise ProblemException(
                    409, "last-owner", "A workspace must keep at least one owner"
                )
        if target["role"] != payload.role:
            await conn.execute(
                update(memberships)
                .where(
                    memberships.c.tenant_id == tenant_id,
                    memberships.c.user_id == user_id,
                )
                .values(role=payload.role, updated_at=func.now())
            )
            await record_audit(
                conn,
                tenant_id=tenant_id,
                actor_user_id=principal.user_id,
                action="member.role_changed",
                target_type="user",
                target_id=str(user_id),
                metadata={"from": target["role"], "to": payload.role},
            )
        row = (
            (
                await conn.execute(
                    select(
                        memberships.c.user_id,
                        memberships.c.role,
                        memberships.c.status,
                        memberships.c.created_at,
                        users.c.email,
                        users.c.display_name,
                    )
                    .select_from(memberships.join(users, memberships.c.user_id == users.c.id))
                    .where(
                        memberships.c.tenant_id == tenant_id,
                        memberships.c.user_id == user_id,
                    )
                )
            )
            .mappings()
            .one()
        )
    return _member_row(row)


@members_router.delete("/members/{user_id}", status_code=204)
async def remove_member(
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    caller_role = await authorize_workspace(engine, principal, tenant_id, "admin")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        target = (
            (
                await conn.execute(
                    select(memberships).where(
                        memberships.c.tenant_id == tenant_id,
                        memberships.c.user_id == user_id,
                        memberships.c.status == "active",
                    )
                )
            )
            .mappings()
            .first()
        )
        if target is None:
            raise ProblemException(404, "member-not-found", "Member not found")
        if user_id == principal.user_id:
            raise ProblemException(
                409, "cannot-remove-self", "You cannot remove your own membership"
            )
        if caller_role == "admin" and target["role"] == "owner":
            raise ProblemException(
                403, "insufficient-role", "Only an owner can remove an owner"
            )
        if target["role"] == "owner" and await _count_owners(conn, tenant_id) <= 1:
            raise ProblemException(
                409, "last-owner", "A workspace must keep at least one owner"
            )
        await conn.execute(
            update(memberships)
            .where(
                memberships.c.tenant_id == tenant_id,
                memberships.c.user_id == user_id,
            )
            .values(status="removed", updated_at=func.now())
        )
        await record_audit(
            conn,
            tenant_id=tenant_id,
            actor_user_id=principal.user_id,
            action="member.removed",
            target_type="user",
            target_id=str(user_id),
        )
    return Response(status_code=204)


async def _find_invitation_by_token(request: Request, token: str):
    settings = get_settings(request)
    engine = get_engine(request)
    _ = settings
    token_hash = hash_token(token)
    async with engine.begin() as conn:
        await conn.execute(select(func.set_config("app.tenant_id", "", True)))
        await conn.execute(
            select(func.set_config("app.invitation_token_hash", token_hash, True))
        )
        row = (
            (
                await conn.execute(
                    select(workspace_invitations).where(
                        workspace_invitations.c.token_hash == token_hash
                    )
                )
            )
            .mappings()
            .first()
        )
        if row is None or row["status"] != "pending":
            raise ProblemException(404, "invitation-not-found", "Invitation not found")
        if row["expires_at"] <= datetime.now(UTC):
            raise ProblemException(410, "invitation-expired", "This invitation has expired")
        workspace = (
            await conn.execute(select(tenants.c.name).where(tenants.c.id == row["tenant_id"]))
        ).scalar_one_or_none()
    return dict(row), workspace


@invitations_router.get("/{token}", response_model=InvitationPublic)
async def get_invitation(token: str, request: Request) -> InvitationPublic:
    row, workspace = await _find_invitation_by_token(request, token)
    return InvitationPublic(
        workspace_name=workspace or "Workspace",
        email=row["email"],
        role=row["role"],
        expires_at=row["expires_at"],
    )


@invitations_router.post("/{token}/accept", response_model=InvitationAcceptResponse)
async def accept_invitation(
    token: str,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> InvitationAcceptResponse:
    token_hash = hash_token(token)
    engine = get_engine(request)
    async with engine.begin() as conn:
        await conn.execute(select(func.set_config("app.tenant_id", "", True)))
        await conn.execute(select(func.set_config("app.user_id", str(principal.user_id), True)))
        await conn.execute(
            select(func.set_config("app.invitation_token_hash", token_hash, True))
        )
        row = (
            (
                await conn.execute(
                    select(workspace_invitations).where(
                        workspace_invitations.c.token_hash == token_hash
                    )
                )
            )
            .mappings()
            .first()
        )
        now = datetime.now(UTC)
        if row is None or row["status"] != "pending":
            raise ProblemException(404, "invitation-not-found", "Invitation not found")
        if row["expires_at"] <= now:
            raise ProblemException(410, "invitation-expired", "This invitation has expired")
        if row["email"].lower() != principal.email.lower():
            raise ProblemException(
                403,
                "invitation-email-mismatch",
                "Sign in with the email address that was invited",
            )
        tenant_id = row["tenant_id"]
        await conn.execute(select(func.set_config("app.tenant_id", str(tenant_id), True)))
        existing = (
            (
                await conn.execute(
                    select(memberships).where(
                        memberships.c.tenant_id == tenant_id,
                        memberships.c.user_id == principal.user_id,
                    )
                )
            )
            .mappings()
            .first()
        )
        if existing is not None and existing["status"] == "active":
            await conn.execute(
                update(workspace_invitations)
                .where(workspace_invitations.c.id == row["id"])
                .values(
                    status="accepted", accepted_at=now, accepted_by=principal.user_id
                )
            )
            return InvitationAcceptResponse(tenant_id=tenant_id, role=existing["role"])
        if existing is None:
            await ensure_can_add_member(conn, tenant_id)
            await conn.execute(
                insert(memberships).values(
                    tenant_id=tenant_id,
                    user_id=principal.user_id,
                    role=row["role"],
                    status="active",
                )
            )
        else:
            await ensure_can_add_member(conn, tenant_id)
            await conn.execute(
                update(memberships)
                .where(
                    memberships.c.tenant_id == tenant_id,
                    memberships.c.user_id == principal.user_id,
                )
                .values(role=row["role"], status="active", updated_at=func.now())
            )
        await conn.execute(
            update(workspace_invitations)
            .where(workspace_invitations.c.id == row["id"])
            .values(status="accepted", accepted_at=now, accepted_by=principal.user_id)
        )
        await record_audit(
            conn,
            tenant_id=tenant_id,
            actor_user_id=principal.user_id,
            action="invitation.accepted",
            target_type="invitation",
            target_id=str(row["id"]),
            metadata={"role": row["role"]},
        )
    return InvitationAcceptResponse(tenant_id=tenant_id, role=row["role"])
