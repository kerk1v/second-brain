from __future__ import annotations

from sqlalchemy import func, insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine

from app.accounts.audit import record_audit
from app.accounts.security import hash_password, verify_password
from app.auth.seed import unique_tenant_slug
from app.billing.plans import ensure_user_billing
from app.config import Settings
from app.ids import new_uuid7
from app.models import memberships, tenants, users


async def ensure_bootstrap_admin(engine: AsyncEngine, settings: Settings) -> None:
    """Create or update the operator account from bootstrap settings.

    Runs at startup; the password comes from deployment secrets and is never
    stored in the repository. When the operator has no active workspace, a
    personal workspace is created once.

    ``memberships`` is protected by forced row-level security, so the
    membership lookup runs after binding the operator's user id to the
    transaction-local ``app.user_id`` setting (the self-membership policy).
    Without that context every startup would see no membership and seed a new
    workspace. A transaction-scoped advisory lock serializes concurrent API
    replicas starting at the same time.
    """
    email = (settings.bootstrap_admin_email or "").strip().lower()
    password = settings.bootstrap_admin_password or ""
    if not email or not password:
        return
    async with engine.begin() as conn:
        await conn.execute(
            text("select pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"bootstrap-admin:{email}"},
        )
        row = (
            (
                await conn.execute(
                    select(users).where(
                        func.lower(users.c.email) == email,
                        users.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            user_id = new_uuid7()
            await conn.execute(
                insert(users).values(
                    id=user_id,
                    email=email,
                    display_name=email.split("@", 1)[0],
                    password_hash=hash_password(password),
                    email_verified_at=func.now(),
                    is_operator=True,
                )
            )
            created = True
        else:
            user_id = row["id"]
            created = False
            values: dict = {"updated_at": func.now()}
            if not verify_password(password, row.get("password_hash")):
                values["password_hash"] = hash_password(password)
                values["failed_login_attempts"] = 0
                values["locked_until"] = None
            if not row.get("is_operator"):
                values["is_operator"] = True
            if row.get("email_verified_at") is None:
                values["email_verified_at"] = func.now()
            if len(values) > 1:
                await conn.execute(
                    update(users).where(users.c.id == user_id).values(**values)
                )

        await ensure_user_billing(conn, user_id)
        # Bind the user context so the RLS self-membership policy exposes the
        # operator's own memberships (app.tenant_id must be empty for that
        # branch of the policy).
        await conn.execute(text("select set_config('app.tenant_id', '', true)"))
        await conn.execute(
            text("select set_config('app.user_id', :uid, true)"),
            {"uid": str(user_id)},
        )
        membership = (
            await conn.execute(
                select(memberships.c.tenant_id)
                .where(
                    memberships.c.user_id == user_id,
                    memberships.c.status == "active",
                )
                .limit(1)
            )
        ).first()
        workspace_created = False
        tenant_id = None
        if membership is None:
            tenant_id = new_uuid7()
            slug = await unique_tenant_slug(conn, "personal", f"{email}-{tenant_id}")
            await conn.execute(
                insert(tenants).values(
                    id=tenant_id, slug=slug, name="Personal", settings={}
                )
            )
            await conn.execute(
                text("select set_config('app.tenant_id', :tid, true)"),
                {"tid": str(tenant_id)},
            )
            await conn.execute(
                insert(memberships).values(
                    tenant_id=tenant_id, user_id=user_id, role="owner", status="active"
                )
            )
            workspace_created = True
        if created or workspace_created:
            await record_audit(
                conn,
                tenant_id=tenant_id,
                actor_user_id=user_id,
                action="operator.bootstrapped",
                target_type="user",
                target_id=str(user_id),
                metadata={"created": created, "workspace_created": workspace_created},
            )
