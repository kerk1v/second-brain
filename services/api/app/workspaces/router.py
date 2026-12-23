from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, insert, select, text, update

from app.accounts.audit import record_audit
from app.auth.dependencies import get_engine, get_principal
from app.auth.principal import Principal
from app.auth.seed import unique_tenant_slug
from app.billing.plans import workspace_owner_id
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import attachments, memberships, tenants, users
from app.tenancy import tenant_transaction, user_transaction

router = APIRouter(prefix="/v1", tags=["me"])

# Child tables deleted before their parents when a workspace is removed. Every
# tenant-owned table is listed; audit_events keeps its rows with tenant_id set
# to null by the foreign key.
WORKSPACE_DELETE_ORDER = (
    "document_links",
    "document_versions",
    "document_tags",
    "document_chunks",
    "document_share_links",
    "pins",
    "reminders",
    "notifications",
    "attachments",
    "attachment_summary_sessions",
    "search_sync_state",
    "realtime_document_states",
    "realtime_snapshots",
    "outbox_events",
    "ai_messages",
    "ai_pending_actions",
    "ai_stream_sessions",
    "ai_threads",
    "ai_provider_configs",
    "ai_user_settings",
    "ai_workspace_settings",
    "ai_usage",
    "support_messages",
    "support_tickets",
    "workspace_invitations",
    "user_workspace_preferences",
    "tag_embeddings",
    "tags",
    "spaces",
    "documents",
    "memberships",
)


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    is_operator: bool = False


class WorkspaceOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    role: str


class MeResponse(BaseModel):
    user: UserOut
    workspaces: list[WorkspaceOut]


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class WorkspaceUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


def _clean_name(value: str) -> str:
    name = " ".join(value.split()).strip()
    if not name:
        raise ProblemException(422, "validation-error", "Workspace name cannot be empty")
    return name[:80]


@router.get("/me", response_model=MeResponse)
async def get_me(
    request: Request, principal: Annotated[Principal, Depends(get_principal)]
) -> MeResponse:
    engine = get_engine(request)
    async with user_transaction(engine, principal.user_id) as conn:
        rows = (
            (
                await conn.execute(
                    select(
                        tenants.c.id,
                        tenants.c.slug,
                        tenants.c.name,
                        memberships.c.role,
                    )
                    .select_from(memberships.join(tenants, memberships.c.tenant_id == tenants.c.id))
                    .where(
                        memberships.c.user_id == principal.user_id,
                        memberships.c.status == "active",
                        tenants.c.deleted_at.is_(None),
                    )
                    .order_by(tenants.c.created_at, tenants.c.id)
                )
            )
            .mappings()
            .all()
        )
    async with user_transaction(engine, principal.user_id) as conn:
        operator_row = (
            await conn.execute(
                select(users.c.is_operator).where(users.c.id == principal.user_id)
            )
        ).first()
    return MeResponse(
        user=UserOut(
            id=principal.user_id,
            email=principal.email,
            display_name=principal.display_name,
            is_operator=bool(operator_row[0]) if operator_row else False,
        ),
        workspaces=[
            WorkspaceOut(id=row["id"], slug=row["slug"], name=row["name"], role=row["role"])
            for row in rows
        ],
    )


@router.post("/workspaces", response_model=WorkspaceOut, status_code=201)
async def create_workspace(
    payload: WorkspaceCreate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> WorkspaceOut:
    name = _clean_name(payload.name)
    engine = get_engine(request)
    tenant_id = new_uuid7()
    async with user_transaction(engine, principal.user_id) as conn:
        slug = await unique_tenant_slug(conn, name, f"{principal.email}-{tenant_id}")
        await conn.execute(
            insert(tenants).values(
                id=tenant_id,
                slug=slug,
                name=name,
                settings={},
            )
        )
        await conn.execute(
            text("select set_config('app.tenant_id', :tid, true)"),
            {"tid": str(tenant_id)},
        )
        await conn.execute(
            insert(memberships).values(
                tenant_id=tenant_id,
                user_id=principal.user_id,
                role="owner",
                status="active",
            )
        )
        await record_audit(
            conn,
            tenant_id=tenant_id,
            actor_user_id=principal.user_id,
            action="workspace.created",
            target_type="tenant",
            target_id=str(tenant_id),
            metadata={"name": name, "slug": slug},
        )
    return WorkspaceOut(id=tenant_id, slug=slug, name=name, role="owner")


async def _load_owned_workspace(
    conn, tenant_id: uuid.UUID, principal: Principal
) -> dict:  # noqa: ANN001
    row = (
        (
            await conn.execute(
                select(tenants.c.id, tenants.c.slug, tenants.c.name).where(
                    tenants.c.id == tenant_id,
                    tenants.c.deleted_at.is_(None),
                )
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise ProblemException(404, "workspace-not-found", "Workspace not found")
    owner_id = await workspace_owner_id(conn, tenant_id)
    if owner_id != principal.user_id:
        raise ProblemException(
            403,
            "workspace-owner-required",
            "Only the workspace owner can change or delete this workspace",
        )
    return dict(row)


@router.patch("/workspaces/{tenant_id}", response_model=WorkspaceOut)
async def update_workspace(
    tenant_id: uuid.UUID,
    payload: WorkspaceUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> WorkspaceOut:
    name = _clean_name(payload.name)
    engine = get_engine(request)
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = await _load_owned_workspace(conn, tenant_id, principal)
        if row["name"] != name:
            await conn.execute(
                update(tenants)
                .where(tenants.c.id == tenant_id)
                .values(name=name, updated_at=func.now())
            )
            await record_audit(
                conn,
                tenant_id=tenant_id,
                actor_user_id=principal.user_id,
                action="workspace.renamed",
                target_type="tenant",
                target_id=str(tenant_id),
                metadata={"from": row["name"], "to": name},
            )
    return WorkspaceOut(id=tenant_id, slug=row["slug"], name=name, role="owner")


@router.delete("/workspaces/{tenant_id}", status_code=204)
async def delete_workspace(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    storage = getattr(request.app.state, "s3_storage", None)
    keys_to_delete: list[str] = []
    async with user_transaction(engine, principal.user_id) as conn:
        # The workspace owner check uses a definer helper; counting the user's
        # other workspaces needs the user-scoped transaction (memberships RLS
        # only exposes rows of the active tenant otherwise).
        row = await _load_owned_workspace(conn, tenant_id, principal)
        other_workspaces = int(
            (
                await conn.execute(
                    select(func.count())
                    .select_from(memberships.join(tenants, memberships.c.tenant_id == tenants.c.id))
                    .where(
                        memberships.c.user_id == principal.user_id,
                        memberships.c.status == "active",
                        tenants.c.deleted_at.is_(None),
                        tenants.c.id != tenant_id,
                    )
                )
            ).scalar_one()
            or 0
        )
        if other_workspaces == 0:
            raise ProblemException(
                409,
                "last-workspace",
                "You cannot delete your only workspace",
            )
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        attachment_rows = (
            await conn.execute(
                select(attachments.c.s3_key, attachments.c.preview_key).where(
                    attachments.c.tenant_id == tenant_id
                )
            )
        ).all()
        for s3_key, preview_key in attachment_rows:
            if s3_key:
                keys_to_delete.append(str(s3_key))
            if preview_key:
                keys_to_delete.append(str(preview_key))
        for table in WORKSPACE_DELETE_ORDER:
            await conn.execute(
                text(f"DELETE FROM {table} WHERE tenant_id = :tid"),
                {"tid": str(tenant_id)},
            )
        await conn.execute(delete_tenant_statement(tenant_id))
        await record_audit(
            conn,
            tenant_id=None,
            actor_user_id=principal.user_id,
            action="workspace.deleted",
            target_type="tenant",
            target_id=str(tenant_id),
            metadata={
                "name": row["name"],
                "slug": row["slug"],
                "attachments": len(attachment_rows),
            },
        )
    if storage is not None:
        for key in keys_to_delete:
            try:
                storage.delete_object(key)
            except Exception:  # noqa: BLE001 - best-effort object cleanup after DB deletion
                pass
    return Response(status_code=204)


def delete_tenant_statement(tenant_id: uuid.UUID):  # noqa: ANN201
    return tenants.delete().where(tenants.c.id == tenant_id)
