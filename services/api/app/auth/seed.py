from __future__ import annotations

import re
import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.billing.plans import ensure_user_billing
from app.config import Settings
from app.ids import new_uuid7
from app.models import documents, memberships, tenants, users


def _welcome_content(title: str) -> dict:
    return {
        "schema_version": 2,
        "doc": {
            "type": "doc",
            "content": [
                {
                    "type": "heading",
                    "attrs": {"level": 1},
                    "content": [{"type": "text", "text": title}],
                },
                {
                    "type": "paragraph",
                    "content": [
                        {
                            "type": "text",
                            "text": "Capture a thought first. Organizing can wait.",
                        }
                    ],
                },
            ],
        },
    }


async def seed_dev_data(engine: AsyncEngine, settings: Settings) -> None:
    email = settings.dev_demo_email.strip().lower()
    async with engine.begin() as conn:
        row = (
            await conn.execute(
                select(users.c.id, users.c.deleted_at).where(
                    func.lower(users.c.email) == email
                )
            )
        ).first()
        if row is None:
            user_id = new_uuid7()
            await conn.execute(
                insert(users).values(
                    id=user_id,
                    email=email,
                    display_name="Demo User",
                )
            )
        else:
            user_id = row[0]
            if row[1] is not None:
                await conn.execute(
                    users.update()
                    .where(users.c.id == user_id)
                    .values(deleted_at=None, updated_at=func.now())
                )
        await ensure_user_billing(conn, user_id)

        for slug, name, doc_title in (
            ("demo-personal", "Personal", "Welcome to your Personal workspace"),
            ("demo-team", "Team", "Welcome to the Team workspace"),
        ):
            trow = (await conn.execute(select(tenants.c.id).where(tenants.c.slug == slug))).first()
            if trow is None:
                tenant_id = new_uuid7()
                await conn.execute(
                    insert(tenants).values(id=tenant_id, slug=slug, name=name, settings={})
                )
            else:
                tenant_id = trow[0]
            await conn.execute(select(func.set_config("app.tenant_id", str(tenant_id), True)))
            await conn.execute(select(func.set_config("app.user_id", str(user_id), True)))
            await conn.execute(
                insert(memberships)
                .values(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    role="owner",
                    status="active",
                )
                .on_conflict_do_nothing(index_elements=["tenant_id", "user_id"])
            )
            existing_doc = (
                await conn.execute(
                    select(documents.c.id).where(
                        documents.c.tenant_id == tenant_id,
                        documents.c.deleted_at.is_(None),
                    )
                )
            ).first()
            if existing_doc is None:
                await conn.execute(
                    insert(documents).values(
                        id=new_uuid7(),
                        tenant_id=tenant_id,
                        title=doc_title,
                        content=_welcome_content(doc_title),
                        plaintext=f"{doc_title}\nCapture a thought first. Organizing can wait.",
                        version=1,
                        created_by=user_id,
                        updated_by=user_id,
                    )
                )


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:40] or "workspace"


async def unique_tenant_slug(conn: AsyncConnection, candidate: str, seed: str) -> str:
    base = slugify(candidate)
    suffix = re.sub(r"[^a-z0-9]", "", seed.lower())[-8:] or uuid.uuid4().hex[:8]
    slug = f"{base}-{suffix}"
    counter = 2
    while (await conn.execute(select(tenants.c.id).where(tenants.c.slug == slug))).first():
        slug = f"{base}-{suffix}-{counter}"
        counter += 1
    return slug
