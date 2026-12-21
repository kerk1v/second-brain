from __future__ import annotations

import re
import uuid
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.auth.dependencies import authorize_workspace, get_engine, get_principal
from app.auth.principal import Principal
from app.models import user_workspace_preferences
from app.tenancy import tenant_transaction

router = APIRouter(prefix="/v1/workspaces/{tenant_id}/preferences", tags=["preferences"])

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

ThemeId = Literal["quiet-rail", "spotlight", "command-deck", "triage-desk"]

DEFAULT_PREFERENCES: dict = {
    "quiet_hours_enabled": True,
    "quiet_hours_start": "22:00",
    "quiet_hours_end": "08:00",
    "timezone": "UTC",
    "theme": "quiet-rail",
    "locale": None,
    "onboarding_dismissed": False,
}


SUPPORTED_LOCALES = ("en", "es", "de", "fr", "it", "pt", "nl", "uk", "pl", "ru")


class Preferences(BaseModel):
    quiet_hours_enabled: bool = True
    quiet_hours_start: str = "22:00"
    quiet_hours_end: str = "08:00"
    timezone: str = "UTC"
    theme: ThemeId = "quiet-rail"
    locale: str | None = None
    onboarding_dismissed: bool = False

    @field_validator("locale")
    @classmethod
    def _check_locale(cls, value: str | None) -> str | None:
        if value is not None and value not in SUPPORTED_LOCALES:
            raise ValueError("Unsupported locale")
        return value

    @field_validator("quiet_hours_start", "quiet_hours_end")
    @classmethod
    def _check_time(cls, value: str) -> str:
        if not TIME_RE.match(value):
            raise ValueError("Time must be HH:MM")
        return value

    @field_validator("timezone")
    @classmethod
    def _check_tz(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Unknown timezone") from exc
        return value


class PreferencesUpdate(BaseModel):
    quiet_hours_enabled: bool | None = None
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None
    timezone: str | None = None
    theme: ThemeId | None = None
    locale: str | None = None
    onboarding_dismissed: bool | None = None

    @field_validator("locale")
    @classmethod
    def _check_locale(cls, value: str | None) -> str | None:
        if value is not None and value not in SUPPORTED_LOCALES:
            raise ValueError("Unsupported locale")
        return value

    @field_validator("quiet_hours_start", "quiet_hours_end")
    @classmethod
    def _check_time(cls, value: str | None) -> str | None:
        if value is not None and not TIME_RE.match(value):
            raise ValueError("Time must be HH:MM")
        return value

    @field_validator("timezone")
    @classmethod
    def _check_tz(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except ZoneInfoNotFoundError as exc:
                raise ValueError("Unknown timezone") from exc
        return value

    @model_validator(mode="after")
    def _non_empty(self) -> PreferencesUpdate:
        if not self.model_fields_set:
            raise ValueError("No changes provided")
        return self


def merge_preferences(settings: dict | None) -> Preferences:
    merged = {**DEFAULT_PREFERENCES, **(settings or {})}
    return Preferences.model_validate(merged)


async def load_preferences(
    conn: AsyncConnection, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> Preferences:
    row = (
        await conn.execute(
            select(user_workspace_preferences.c.settings).where(
                user_workspace_preferences.c.tenant_id == tenant_id,
                user_workspace_preferences.c.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    return merge_preferences(row)


@router.get("", response_model=Preferences)
async def get_preferences(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Preferences:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        return await load_preferences(conn, tenant_id, principal.user_id)


@router.put("", response_model=Preferences)
async def update_preferences(
    tenant_id: uuid.UUID,
    payload: PreferencesUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(get_principal)],
) -> Preferences:
    engine = get_engine(request)
    await authorize_workspace(engine, principal, tenant_id, "viewer")
    async with tenant_transaction(engine, tenant_id, principal.user_id) as conn:
        current = await load_preferences(conn, tenant_id, principal.user_id)
        merged = current.model_dump()
        for key in payload.model_fields_set:
            merged[key] = getattr(payload, key)
        validated = Preferences.model_validate(merged)
        stmt = (
            insert(user_workspace_preferences)
            .values(
                tenant_id=tenant_id,
                user_id=principal.user_id,
                settings=validated.model_dump(),
            )
            .on_conflict_do_update(
                index_elements=["tenant_id", "user_id"],
                set_={"settings": validated.model_dump(), "updated_at": func.now()},
            )
        )
        await conn.execute(stmt)
        return validated
