from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class DocumentContent(BaseModel):
    schema_version: Literal[1] = 1
    blocks: list[dict[str, Any]] = Field(default_factory=list)


class DocumentCreate(BaseModel):
    title: str = Field(default="", max_length=500)
    content: DocumentContent | None = None


class DocumentUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    content: DocumentContent | None = None
    expected_version: int = Field(ge=1)

    @model_validator(mode="after")
    def _at_least_one_change(self) -> DocumentUpdate:
        if self.title is None and self.content is None:
            raise ValueError("At least one of title or content must be provided")
        return self


class DocumentSummary(BaseModel):
    id: uuid.UUID
    title: str
    version: int
    created_at: datetime
    updated_at: datetime


class DocumentDetail(DocumentSummary):
    content: dict[str, Any]
    plaintext: str
    created_by: uuid.UUID
    updated_by: uuid.UUID


class DocumentListResponse(BaseModel):
    items: list[DocumentSummary]
    next_cursor: str | None = None
