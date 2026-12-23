from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.auth.dependencies import get_engine, get_settings
from app.auth.seed import unique_tenant_slug
from app.auth.tokens import create_session_token
from app.billing.plans import ensure_user_billing
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import memberships, tenants, users

router = APIRouter(prefix="/v1/dev", tags=["dev-auth"])


class DevSessionRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    display_name: str | None = Field(default=None, max_length=200)


@router.get("/options")
async def dev_options(request: Request) -> dict:
    settings = get_settings(request)
    if settings.auth_mode != "dev":
        raise ProblemException(404, "not-found", "Dev auth is not enabled")
    return {
        "enabled": True,
        "allow_signup": settings.dev_allow_signup,
        "demo_email": settings.dev_demo_email if settings.dev_seed else None,
    }


@router.post("/session")
async def create_dev_session(payload: DevSessionRequest, request: Request) -> dict:
    settings = get_settings(request)
    if settings.auth_mode != "dev":
        raise ProblemException(404, "not-found", "Dev auth is not enabled")
    email = payload.email.strip().lower()
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise ProblemException(422, "validation-error", "A valid email is required")

    engine = get_engine(request)
    async with engine.begin() as conn:
        row = (
            (
                await conn.execute(
                    select(
                        users.c.id,
                        users.c.email,
                        users.c.display_name,
                        users.c.deleted_at,
                    ).where(func.lower(users.c.email) == email)
                )
            )
            .mappings()
            .first()
        )
        if row is not None:
            if row.get("deleted_at") is not None:
                raise ProblemException(403, "account-disabled", "This account is disabled")
            user_id = row["id"]
            display_name = row["display_name"]
            created = False
        else:
            if not settings.dev_allow_signup:
                raise ProblemException(
                    403,
                    "signup-disabled",
                    "Sign-up is disabled; use a seeded account",
                )
            user_id = new_uuid7()
            display_name = (payload.display_name or email.split("@", 1)[0]).strip()
            await conn.execute(
                insert(users).values(
                    id=user_id,
                    email=email,
                    display_name=display_name,
                )
            )
            await ensure_user_billing(conn, user_id)
            tenant_id = new_uuid7()
            slug = await unique_tenant_slug(conn, "personal", f"{email}-{tenant_id}")
            await conn.execute(
                insert(tenants).values(id=tenant_id, slug=slug, name="Personal", settings={})
            )
            await conn.execute(select(func.set_config("app.tenant_id", str(tenant_id), True)))
            await conn.execute(select(func.set_config("app.user_id", str(user_id), True)))
            await conn.execute(
                insert(memberships).values(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    role="owner",
                    status="active",
                )
            )
            created = True

    token = create_session_token(user_id, settings)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": settings.dev_session_ttl_seconds,
        "created": created,
        "user": {
            "id": str(user_id),
            "email": email,
            "display_name": display_name,
        },
    }
