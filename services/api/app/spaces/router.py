from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, insert, select, update

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.errors import ProblemException
from app.ids import new_uuid7
from app.models import documents, spaces
from app.preferences.router import SUPPORTED_LOCALES, load_preferences
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/spaces", tags=["spaces"])


SpaceKind = Literal["project", "area", "resource", "archive"]
SpaceStatus = Literal["active", "paused", "completed"]


class SpaceOut(BaseModel):
    id: uuid.UUID
    name: str
    icon: str | None = None
    position: int
    kind: str = "resource"
    outcome: str | None = None
    status: str = "active"
    due_date: date | None = None
    archived_at: datetime | None = None
    created_at: datetime


class SpaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    icon: str | None = Field(default=None, max_length=40)
    position: int = Field(default=0, ge=0, le=10000)
    kind: SpaceKind = "resource"
    outcome: str | None = Field(default=None, max_length=500)
    status: SpaceStatus = "active"
    due_date: date | None = None


class SpaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    icon: str | None = Field(default=None, max_length=40)
    position: int | None = Field(default=None, ge=0, le=10000)
    kind: SpaceKind | None = None
    outcome: str | None = Field(default=None, max_length=500)
    status: SpaceStatus | None = None
    due_date: date | None = None
    archived: bool | None = None


SPACE_COLUMNS = (
    spaces.c.id,
    spaces.c.name,
    spaces.c.icon,
    spaces.c.position,
    spaces.c.kind,
    spaces.c.outcome,
    spaces.c.status,
    spaces.c.due_date,
    spaces.c.archived_at,
    spaces.c.created_at,
)


PARA_KINDS = ("project", "area", "resource", "archive")
PARA_POSITIONS = {"project": 0, "area": 1, "resource": 2, "archive": 3}

# Localized names for the PARA starter spaces, in kind order
# (project, area, resource, archive).
PARA_NAMES: dict[str, tuple[str, str, str, str]] = {
    "en": ("Projects", "Areas", "Resources", "Archive"),
    "es": ("Proyectos", "Áreas", "Recursos", "Archivo"),
    "de": ("Projekte", "Bereiche", "Ressourcen", "Archiv"),
    "fr": ("Projets", "Domaines", "Ressources", "Archives"),
    "it": ("Progetti", "Aree", "Risorse", "Archivio"),
    "pt": ("Projetos", "Áreas", "Recursos", "Arquivo"),
    "nl": ("Projecten", "Gebieden", "Bronnen", "Archief"),
    "uk": ("Проєкти", "Сфери", "Ресурси", "Архів"),
    "pl": ("Projekty", "Obszary", "Zasoby", "Archiwum"),
    "ru": ("Проекты", "Области", "Ресурсы", "Архив"),
}


def para_template(locale: str) -> tuple[tuple[str, str, int], ...]:
    names = PARA_NAMES.get(locale, PARA_NAMES["en"])
    return tuple(
        (name, kind, PARA_POSITIONS[kind])
        for name, kind in zip(names, PARA_KINDS, strict=True)
    )


@router.get("", response_model=list[SpaceOut])
async def list_spaces(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    include_archived: bool = False,
    kind: SpaceKind | None = None,
    status: SpaceStatus | None = None,
) -> list[SpaceOut]:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        stmt = select(*SPACE_COLUMNS).where(
            spaces.c.tenant_id == tenant_id,
            spaces.c.deleted_at.is_(None),
        )
        if not include_archived:
            stmt = stmt.where(spaces.c.archived_at.is_(None))
        if kind is not None:
            stmt = stmt.where(spaces.c.kind == kind)
        if status is not None:
            stmt = stmt.where(spaces.c.status == status)
        rows = (
            (
                await conn.execute(
                    stmt.order_by(spaces.c.position, spaces.c.created_at, spaces.c.id)
                )
            )
            .mappings()
            .all()
        )
    return [SpaceOut.model_validate(dict(row)) for row in rows]


@router.post("", response_model=SpaceOut, status_code=201)
async def create_space(
    tenant_id: uuid.UUID,
    payload: SpaceCreate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> SpaceOut:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    space_id = new_uuid7()
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    insert(spaces)
                    .values(
                        id=space_id,
                        tenant_id=tenant_id,
                        name=payload.name.strip(),
                        icon=payload.icon,
                        position=payload.position,
                        kind=payload.kind,
                        outcome=payload.outcome,
                        status=payload.status,
                        due_date=payload.due_date,
                    )
                    .returning(spaces)
                )
            )
            .mappings()
            .one()
        )
    return SpaceOut.model_validate(dict(row))


@router.post("/para", response_model=list[SpaceOut], status_code=201)
async def create_para_spaces(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
    locale: str | None = None,
) -> list[SpaceOut]:
    """Create or restore the PARA starter spaces (idempotent).

    Names are localized to the requested locale (or the user's saved language
    preference, falling back to English). Active spaces of a PARA kind are
    left alone and never renamed; archived spaces of a kind are restored so
    the action keeps working after an accidental archive.
    """
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    if locale is not None and locale not in SUPPORTED_LOCALES:
        raise ProblemException(422, "validation-error", "Unsupported locale")
    created: list[dict] = []
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        if locale is None:
            prefs = await load_preferences(conn, tenant_id, principal.user_id)
            locale = prefs.locale or "en"
        template = para_template(locale)
        existing = (
            (
                await conn.execute(
                    select(
                        spaces.c.id,
                        spaces.c.name,
                        spaces.c.kind,
                        spaces.c.archived_at,
                    )
                    .where(
                        spaces.c.tenant_id == tenant_id,
                        spaces.c.deleted_at.is_(None),
                    )
                    .order_by(spaces.c.created_at, spaces.c.id)
                )
            )
            .mappings()
            .all()
        )
        active_names = {
            str(row["name"]).lower() for row in existing if row["archived_at"] is None
        }
        active_kinds = {row["kind"] for row in existing if row["archived_at"] is None}
        archived_by_kind: dict[str, dict] = {}
        for row in existing:
            if row["archived_at"] is not None and row["kind"] not in archived_by_kind:
                archived_by_kind[row["kind"]] = dict(row)
        for name, kind, position in template:
            if name.lower() in active_names or kind in active_kinds:
                continue
            archived = archived_by_kind.get(kind)
            if archived is not None:
                # Restore an archived space of this PARA kind instead of
                # creating a duplicate, so notes already filed there reappear.
                row = (
                    (
                        await conn.execute(
                            update(spaces)
                            .where(
                                spaces.c.id == archived["id"],
                                spaces.c.tenant_id == tenant_id,
                            )
                            .values(archived_at=None)
                            .returning(spaces)
                        )
                    )
                    .mappings()
                    .one()
                )
                created.append(dict(row))
                continue
            row = (
                (
                    await conn.execute(
                        insert(spaces)
                        .values(
                            id=new_uuid7(),
                            tenant_id=tenant_id,
                            name=name,
                            icon=None,
                            position=position,
                            kind=kind,
                            status="active",
                        )
                        .returning(spaces)
                    )
                )
                .mappings()
                .one()
            )
            created.append(dict(row))
    return [SpaceOut.model_validate(row) for row in created]


@router.patch("/{space_id}", response_model=SpaceOut)
async def update_space(
    tenant_id: uuid.UUID,
    space_id: uuid.UUID,
    payload: SpaceUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> SpaceOut:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    values: dict = {}
    if payload.name is not None:
        values["name"] = payload.name.strip()
    if payload.icon is not None:
        values["icon"] = payload.icon
    if payload.position is not None:
        values["position"] = payload.position
    if payload.kind is not None:
        values["kind"] = payload.kind
    if payload.outcome is not None:
        values["outcome"] = payload.outcome.strip() or None
    elif "outcome" in payload.model_fields_set:
        values["outcome"] = None
    if payload.status is not None:
        values["status"] = payload.status
    if payload.due_date is not None:
        values["due_date"] = payload.due_date
    elif "due_date" in payload.model_fields_set:
        values["due_date"] = None
    if payload.archived is not None:
        if payload.archived:
            values["archived_at"] = func.now()
        else:
            values["archived_at"] = None
    if not values:
        raise ProblemException(422, "validation-error", "No changes provided")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    update(spaces)
                    .where(
                        spaces.c.id == space_id,
                        spaces.c.tenant_id == tenant_id,
                        spaces.c.deleted_at.is_(None),
                    )
                    .values(**values)
                    .returning(spaces)
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        raise ProblemException(404, "space-not-found", "Space not found")
    return SpaceOut.model_validate(dict(row))


@router.delete("/{space_id}/permanent", status_code=204)
async def permanently_delete_space(
    tenant_id: uuid.UUID,
    space_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    """Permanently delete an archived space.

    Notes filed in the space are preserved and moved to the Inbox (their own
    archive state is unchanged). Only archived spaces can be permanently
    deleted; active spaces must be archived first to avoid accidental loss.
    """
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            (
                await conn.execute(
                    select(spaces.c.id, spaces.c.archived_at).where(
                        spaces.c.id == space_id,
                        spaces.c.tenant_id == tenant_id,
                        spaces.c.deleted_at.is_(None),
                    )
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            raise ProblemException(404, "space-not-found", "Space not found")
        if row["archived_at"] is None:
            raise ProblemException(
                409,
                "space-not-archived",
                "Archive the space before permanently deleting it",
            )
        await conn.execute(
            update(documents)
            .where(
                documents.c.tenant_id == tenant_id,
                documents.c.space_id == space_id,
            )
            .values(space_id=None, inbox=True)
        )
        await conn.execute(
            delete(spaces).where(
                spaces.c.id == space_id,
                spaces.c.tenant_id == tenant_id,
                spaces.c.archived_at.is_not(None),
            )
        )
    return Response(status_code=204)


@router.delete("/{space_id}", status_code=204)
async def delete_space(
    tenant_id: uuid.UUID,
    space_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Response:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "member")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        row = (
            await conn.execute(
                update(spaces)
                .where(
                    spaces.c.id == space_id,
                    spaces.c.tenant_id == tenant_id,
                    spaces.c.deleted_at.is_(None),
                )
                .values(deleted_at=func.now())
                .returning(spaces.c.id)
            )
        ).first()
        if row is None:
            raise ProblemException(404, "space-not-found", "Space not found")
        await conn.execute(
            update(documents)
            .where(
                documents.c.tenant_id == tenant_id,
                documents.c.space_id == space_id,
            )
            .values(space_id=None, inbox=True)
        )
    return Response(status_code=204)
