from __future__ import annotations

import uuid

from fastapi import APIRouter, Request
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from svix.webhooks import Webhook, WebhookVerificationError

from app.auth.seed import unique_tenant_slug
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import memberships, tenants, users, webhook_events

router = APIRouter(prefix="/v1/webhooks", tags=["webhooks"])

CLERK_ROLE_MAP = {
    "org:admin": "admin",
    "org:member": "member",
    "org:viewer": "viewer",
}


def _extract_email(data: dict) -> str:
    emails = data.get("email_addresses") or []
    primary_id = data.get("primary_email_address_id")
    for item in emails:
        if isinstance(item, dict) and item.get("id") == primary_id:
            return str(item.get("email_address") or "")
    for item in emails:
        if isinstance(item, dict) and item.get("email_address"):
            return str(item["email_address"])
    return ""


def _display_name(data: dict, email: str) -> str:
    names = [data.get("first_name"), data.get("last_name")]
    joined = " ".join(str(n).strip() for n in names if n and str(n).strip())
    if joined:
        return joined
    username = data.get("username")
    if username:
        return str(username)
    return email.split("@", 1)[0] if email else "User"


async def _set_tenant_context(conn, tenant_id: uuid.UUID) -> None:
    await conn.execute(select(func.set_config("app.tenant_id", str(tenant_id), True)))
    await conn.execute(select(func.set_config("app.user_id", "", True)))


async def _apply_user_event(conn, event_type: str, data: dict) -> None:
    clerk_user_id = str(data.get("id") or "")
    if not clerk_user_id:
        raise ProblemException(400, "invalid-webhook", "Missing user id")
    if event_type == "user.deleted":
        await conn.execute(
            update(users)
            .where(users.c.clerk_user_id == clerk_user_id)
            .values(deleted_at=func.now(), updated_at=func.now())
        )
        return
    email = _extract_email(data).lower()
    display_name = _display_name(data, email)
    existing = (
        await conn.execute(select(users.c.id).where(users.c.clerk_user_id == clerk_user_id))
    ).scalar_one_or_none()
    if existing is None:
        await conn.execute(
            insert(users).values(
                id=new_uuid7(),
                clerk_user_id=clerk_user_id,
                email=email,
                display_name=display_name,
            )
        )
    else:
        await conn.execute(
            update(users)
            .where(users.c.id == existing)
            .values(
                email=email,
                display_name=display_name,
                deleted_at=None,
                updated_at=func.now(),
            )
        )


async def _apply_organization_event(conn, event_type: str, data: dict) -> None:
    clerk_org_id = str(data.get("id") or "")
    if not clerk_org_id:
        raise ProblemException(400, "invalid-webhook", "Missing organization id")
    existing = (
        await conn.execute(select(tenants.c.id).where(tenants.c.clerk_org_id == clerk_org_id))
    ).scalar_one_or_none()
    if event_type == "organization.deleted":
        if existing is not None:
            await conn.execute(
                update(tenants)
                .where(tenants.c.id == existing)
                .values(deleted_at=func.now(), updated_at=func.now())
            )
            await _set_tenant_context(conn, existing)
            await conn.execute(
                update(memberships)
                .where(memberships.c.tenant_id == existing)
                .values(status="removed", updated_at=func.now())
            )
        return
    name = str(data.get("name") or data.get("slug") or "Workspace")
    if existing is not None:
        await conn.execute(
            update(tenants)
            .where(tenants.c.id == existing)
            .values(name=name, deleted_at=None, updated_at=func.now())
        )
        return
    candidate = str(data.get("slug") or name)
    slug = await unique_tenant_slug(conn, candidate, clerk_org_id)
    await conn.execute(
        insert(tenants).values(
            id=new_uuid7(),
            slug=slug,
            name=name,
            clerk_org_id=clerk_org_id,
            settings={},
        )
    )


async def _apply_membership_event(conn, event_type: str, data: dict) -> None:
    org = data.get("organization") or {}
    public_user = data.get("public_user_data") or {}
    clerk_org_id = str(org.get("id") or data.get("organization_id") or "")
    clerk_user_id = str(public_user.get("user_id") or data.get("user_id") or "")
    if not clerk_org_id or not clerk_user_id:
        raise ProblemException(400, "invalid-webhook", "Missing membership identifiers")

    tenant_id = (
        await conn.execute(select(tenants.c.id).where(tenants.c.clerk_org_id == clerk_org_id))
    ).scalar_one_or_none()
    if tenant_id is None:
        raise ProblemException(503, "entity-not-synced", "Organization not synced yet")
    user_id = (
        await conn.execute(select(users.c.id).where(users.c.clerk_user_id == clerk_user_id))
    ).scalar_one_or_none()
    if user_id is None:
        raise ProblemException(503, "entity-not-synced", "User not synced yet")

    await _set_tenant_context(conn, tenant_id)
    existing_role = (
        await conn.execute(
            select(memberships.c.role).where(
                memberships.c.tenant_id == tenant_id,
                memberships.c.user_id == user_id,
            )
        )
    ).scalar_one_or_none()

    if event_type == "organizationMembership.deleted":
        if existing_role is not None:
            await conn.execute(
                update(memberships)
                .where(
                    memberships.c.tenant_id == tenant_id,
                    memberships.c.user_id == user_id,
                )
                .values(status="removed", updated_at=func.now())
            )
        return

    mapped = CLERK_ROLE_MAP.get(str(data.get("role") or ""), "member")
    if (
        existing_role is not None
        and existing_role == "owner"
        and mapped
        in (
            "admin",
            "owner",
        )
    ):
        final_role = "owner"
    elif mapped == "admin":
        owner_count = (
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
        final_role = "owner" if owner_count == 0 else "admin"
    else:
        final_role = mapped

    if existing_role is None:
        await conn.execute(
            insert(memberships).values(
                tenant_id=tenant_id,
                user_id=user_id,
                role=final_role,
                status="active",
            )
        )
    else:
        await conn.execute(
            update(memberships)
            .where(
                memberships.c.tenant_id == tenant_id,
                memberships.c.user_id == user_id,
            )
            .values(role=final_role, status="active", updated_at=func.now())
        )


async def _apply_event(conn, event_type: str, data: dict) -> None:
    if event_type in ("user.created", "user.updated", "user.deleted"):
        await _apply_user_event(conn, event_type, data)
    elif event_type in (
        "organization.created",
        "organization.updated",
        "organization.deleted",
    ):
        await _apply_organization_event(conn, event_type, data)
    elif event_type in (
        "organizationMembership.created",
        "organizationMembership.updated",
        "organizationMembership.deleted",
    ):
        await _apply_membership_event(conn, event_type, data)


@router.post("/clerk")
async def clerk_webhook(request: Request) -> dict:
    settings = request.app.state.settings
    if not settings.clerk_webhook_secret:
        raise ProblemException(
            503, "webhook-not-configured", "Clerk webhook secret is not configured"
        )
    body = await request.body()
    headers = {key.lower(): value for key, value in request.headers.items()}
    try:
        event = Webhook(settings.clerk_webhook_secret).verify(body, headers)
    except WebhookVerificationError as exc:
        raise ProblemException(
            400, "invalid-webhook-signature", "Invalid webhook signature"
        ) from exc
    event_id = headers.get("svix-id") or str(event.get("id") or "")
    if not event_id:
        raise ProblemException(400, "invalid-webhook", "Missing webhook event id")
    event_type = str(event.get("type") or "")
    data = event.get("data") or {}
    engine = request.app.state.engine
    async with engine.begin() as conn:
        inserted = (
            await conn.execute(
                insert(webhook_events)
                .values(event_id=event_id, event_type=event_type)
                .on_conflict_do_nothing(index_elements=["event_id"])
                .returning(webhook_events.c.event_id)
            )
        ).first()
        if inserted is None:
            return {"status": "duplicate"}
        await _apply_event(conn, event_type, data)
    return {"status": "processed"}
