from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class DocumentContent(BaseModel):
    schema_version: Literal[1] = 1
    blocks: list[dict[str, Any]] = Field(default_factory=list)


class TagOut(BaseModel):
    id: uuid.UUID
    name: str
    color: str | None = None


class DocumentCreate(BaseModel):
    title: str = Field(default="", max_length=500)
    content: DocumentContent | None = None
    space_id: uuid.UUID | None = None
    tag_names: list[str] = Field(default_factory=list)


class DocumentUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    content: DocumentContent | None = None
    space_id: uuid.UUID | None = None
    tag_names: list[str] | None = None
    save_source: Literal["autosave", "manual", "session_end", "import"] = "autosave"
    expected_version: int = Field(ge=1)

    @model_validator(mode="after")
    def _at_least_one_change(self) -> DocumentUpdate:
        if (
            self.title is None
            and self.content is None
            and "space_id" not in self.model_fields_set
            and self.tag_names is None
        ):
            raise ValueError("At least one change must be provided")
        return self


class DocumentSummary(BaseModel):
    id: uuid.UUID
    title: str
    version: int
    created_at: datetime
    updated_at: datetime
    space_id: uuid.UUID | None = None
    inbox: bool = True


class DocumentDetail(DocumentSummary):
    content: dict[str, Any]
    plaintext: str
    created_by: uuid.UUID
    updated_by: uuid.UUID
    content_hash: str = ""
    tags: list[TagOut] = Field(default_factory=list)


class DocumentListResponse(BaseModel):
    items: list[DocumentSummary]
    next_cursor: str | None = None


class VersionSummary(BaseModel):
    id: uuid.UUID
    version: int
    title: str
    source: str
    created_by: uuid.UUID
    created_at: datetime


class VersionDetail(VersionSummary):
    document_id: uuid.UUID
    content: dict[str, Any]
    plaintext: str
    content_hash: str


class VersionListResponse(BaseModel):
    items: list[VersionSummary]


class RestoreRequest(BaseModel):
    expected_version: int = Field(ge=1)


class CaptureRequest(BaseModel):
    text: str = Field(min_length=1, max_length=200_000)
    title: str | None = Field(default=None, max_length=500)
    tag_names: list[str] = Field(default_factory=list)


class BacklinkListResponse(BaseModel):
    items: list[DocumentSummary]
