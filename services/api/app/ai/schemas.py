from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field


class ProviderModelOut(BaseModel):
    model: str
    capabilities: list[str]
    dimensions: list[int]
    reasoning_efforts: list[str]
    context_window: int | None


class ProviderOut(BaseModel):
    id: str
    label: str
    capabilities: list[str]
    default_models: dict[str, str]
    requires_credentials: bool = True
    models: list[ProviderModelOut]


class ProviderListResponse(BaseModel):
    providers: list[ProviderOut]


class CredentialCreate(BaseModel):
    provider: str = Field(min_length=1, max_length=40)
    api_key: str = Field(min_length=8, max_length=4096)
    scope: Literal["tenant", "user"] = "user"
    label: str = Field(default="", max_length=120)
    default_model: str | None = Field(default=None, max_length=120)
    default_reasoning_effort: str | None = Field(default=None, max_length=20)


class CredentialOut(BaseModel):
    id: uuid.UUID
    provider: str
    scope: str
    label: str
    credential_hint: str
    status: str
    config: dict[str, Any]
    last_verified_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CredentialListResponse(BaseModel):
    items: list[CredentialOut]


class CredentialVerifyResponse(BaseModel):
    status: str
    provider: str
    models: list[str]


class WorkspaceAISettingsUpdate(BaseModel):
    semantic_enabled: bool | None = None
    embedding_provider: str | None = None
    embedding_model: str | None = None
    rerank_enabled: bool | None = None
    rerank_provider: str | None = None
    rerank_model: str | None = None
    monthly_budget_usd: Decimal | None = Field(default=None, ge=0, le=1_000_000)
    soft_warning_percent: int | None = Field(default=None, ge=1, le=100)
    allow_personal_credentials: bool | None = None
    assistant_enabled: bool | None = None
    default_provider: str | None = None
    default_model: str | None = None
    default_reasoning_effort: str | None = None


class WorkspaceAISettingsOut(BaseModel):
    semantic_enabled: bool
    embedding_provider: str | None
    embedding_model: str | None
    embedding_dimensions: int
    embedding_generation: str
    rerank_enabled: bool
    rerank_provider: str | None
    rerank_model: str | None
    monthly_budget_usd: float | None
    soft_warning_percent: int
    allow_personal_credentials: bool
    assistant_enabled: bool = False
    default_provider: str | None = None
    default_model: str | None = None
    default_reasoning_effort: str | None = None
    reembed_status: str | None
    reembed_target_provider: str | None
    reembed_target_model: str | None
    reembed_target_generation: str | None
    embedding_ready: bool = True
    rerank_ready: bool = True
    user_monthly_budget_usd: float | None


class UserAISettingsUpdate(BaseModel):
    monthly_budget_usd: Decimal | None = Field(default=None, ge=0, le=1_000_000)
    default_provider: str | None = None
    default_model: str | None = None
    default_reasoning_effort: str | None = None
    assistant_opt_out: bool | None = None


class UserAISettingsOut(BaseModel):
    monthly_budget_usd: float | None
    default_provider: str | None = None
    default_model: str | None = None
    default_reasoning_effort: str | None = None
    assistant_opt_out: bool = False


class BackfillResponse(BaseModel):
    status: str
