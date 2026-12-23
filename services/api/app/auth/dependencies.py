from __future__ import annotations

import uuid

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from app.auth.principal import Principal
from app.auth.tokens import password_version, verify_session_token
from app.config import Settings
from app.errors import ProblemException
from app.models import memberships, tenants, users
from app.tenancy import user_transaction

ROLE_ORDER = {"viewer": 0, "member": 1, "admin": 2, "owner": 3}


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_engine(request: Request) -> AsyncEngine:
    return request.app.state.engine


def _unauthorized(detail: str) -> ProblemException:
    return ProblemException(
        401,
        "unauthorized",
        detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_principal(request: Request) -> Principal:
    settings: Settings = request.app.state.settings
    auth_header = request.headers.get("authorization")
    if not auth_header or not auth_header.lower().startswith("bearer "):
        raise _unauthorized("Missing bearer token")
    token = auth_header[7:].strip()
    if not token:
        raise _unauthorized("Missing bearer token")

    engine: AsyncEngine = request.app.state.engine
    user_id, issued_at, token_password_version = verify_session_token(token, settings)
    stmt = select(users).where(users.c.id == user_id)

    async with engine.connect() as conn:
        row = (await conn.execute(stmt)).mappings().first()
    if row is None or row["deleted_at"] is not None:
        raise _unauthorized("Unknown or disabled user")
    changed_at = row.get("password_changed_at")
    if changed_at is not None:
        current_version = password_version(row.get("password_hash"))
        if (
            issued_at < int(changed_at.timestamp())
            or token_password_version != current_version
        ):
            raise _unauthorized("Session expired after password change")
    return Principal(
        user_id=row["id"],
        email=row["email"],
        display_name=row["display_name"],
    )


def ensure_min_role(role: str, minimum: str) -> None:
    if ROLE_ORDER.get(role, -1) < ROLE_ORDER[minimum]:
        raise ProblemException(
            403,
            "insufficient-role",
            f"This action requires the {minimum} role or higher",
        )


async def resolve_membership_role(
    engine: AsyncEngine, user_id: uuid.UUID, tenant_id: uuid.UUID
) -> str | None:
    async with user_transaction(engine, user_id) as conn:
        result = await conn.execute(
            select(memberships.c.role)
            .select_from(memberships.join(tenants, memberships.c.tenant_id == tenants.c.id))
            .where(
                memberships.c.tenant_id == tenant_id,
                memberships.c.user_id == user_id,
                memberships.c.status == "active",
                tenants.c.deleted_at.is_(None),
            )
        )
        return result.scalar_one_or_none()


async def authorize_workspace(
    engine: AsyncEngine,
    principal: Principal,
    tenant_id: uuid.UUID,
    minimum_role: str = "viewer",
) -> str:
    role = await resolve_membership_role(engine, principal.user_id, tenant_id)
    if role is None:
        raise ProblemException(
            403,
            "workspace-access-denied",
            "You do not have access to this workspace",
        )
    ensure_min_role(role, minimum_role)
    return role
