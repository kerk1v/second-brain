from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ThreadCreate(BaseModel):
    title: str = Field(default="", max_length=200)


class ThreadSummary(BaseModel):
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ThreadListResponse(BaseModel):
    items: list[ThreadSummary]


class CitationOut(BaseModel):
    index: int
    document_id: uuid.UUID
    title: str
    snippet: str = ""


class MessageOut(BaseModel):
    id: uuid.UUID
    role: str
    mode: str
    content: str
    citations: list[CitationOut] = Field(default_factory=list)
    provider: str | None = None
    model: str | None = None
    reasoning_effort: str | None = None
    usage_id: uuid.UUID | None = None
    created_at: datetime


class PendingActionOut(BaseModel):
    id: uuid.UUID
    thread_id: uuid.UUID
    action_type: str
    target_document_id: uuid.UUID | None = None
    payload: dict[str, Any]
    preview: dict[str, Any]
    status: str
    result_document_id: uuid.UUID | None = None
    error: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None


class ThreadDetail(BaseModel):
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime
    messages: list[MessageOut]
    pending_actions: list[PendingActionOut]


class AssistantRequest(BaseModel):
    mode: Literal["ask", "chat", "summarize", "suggest"] = "ask"
    question: str | None = Field(default=None, max_length=4000)
    thread_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    selection: str | None = Field(default=None, max_length=8000)
    provider: str | None = None
    model: str | None = None
    reasoning_effort: str | None = None


class AssistantContextResponse(BaseModel):
    request_id: uuid.UUID
    thread_id: uuid.UUID
    user_message_id: uuid.UUID
    mode: str
    provider: str
    model: str
    reasoning_effort: str | None = None
    citations: list[CitationOut]
    budget: dict[str, Any]


class AssistantCompleteRequest(BaseModel):
    request_id: uuid.UUID
    text: str = Field(default="", max_length=200_000)
    status: Literal["ok", "error", "cancelled"] = "ok"
    error: str | None = Field(default=None, max_length=500)
    usage_reported: bool = False
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cached_input_tokens: int = Field(default=0, ge=0)
    reasoning_tokens: int = Field(default=0, ge=0)
    latency_ms: int | None = Field(default=None, ge=0)


class AssistantCompleteResponse(BaseModel):
    message_id: uuid.UUID | None = None
    thread_id: uuid.UUID
    usage_id: uuid.UUID | None = None
    content: str = ""
    citations: list[CitationOut] = Field(default_factory=list)
    pending_actions: list[PendingActionOut] = Field(default_factory=list)


class ActionResolutionResponse(BaseModel):
    action: PendingActionOut
    result_document_id: uuid.UUID | None = None
