from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator, model_validator


class DocumentContent(BaseModel):
    """Content wrapper: v2 ProseMirror doc, or legacy v1 blocks (normalised on write)."""

    schema_version: Literal[1, 2] = 2
    doc: dict[str, Any] | None = None
    blocks: list[dict[str, Any]] | None = None

    @model_validator(mode="before")
    @classmethod
    def _default_empty(cls, data: Any) -> Any:
        if isinstance(data, dict) and not any(
            key in data for key in ("schema_version", "doc", "blocks")
        ):
            from app.documents.legacy_blocks import empty_doc

            return {"schema_version": 2, "doc": empty_doc()}
        return data

    @model_validator(mode="after")
    def _validate_shape(self) -> DocumentContent:
        if self.schema_version == 1:
            if self.blocks is None:
                raise ValueError("schema_version 1 requires blocks")
            if self.doc is not None:
                raise ValueError("schema_version 1 must not include doc")
        else:
            if self.blocks is not None:
                raise ValueError("schema_version 2 must not include blocks")
            if not isinstance(self.doc, dict) or self.doc.get("type") != "doc":
                raise ValueError("schema_version 2 requires a ProseMirror doc")
            content = self.doc.get("content")
            if content is not None and not isinstance(content, list):
                raise ValueError("doc.content must be a list")
        return self

    def normalized(self) -> dict[str, Any]:
        from app.documents.legacy_blocks import convert_blocks, empty_doc

        if self.schema_version == 1:
            return {
                "schema_version": 2,
                "doc": convert_blocks(self.blocks or []),
            }
        return {
            "schema_version": 2,
            "doc": self.doc if isinstance(self.doc, dict) else empty_doc(),
        }


class TagOut(BaseModel):
    id: uuid.UUID
    name: str
    color: str | None = None


def _clean_source_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    parsed = urlsplit(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("source_url must be an http(s) URL")
    if len(cleaned) > 2000:
        raise ValueError("source_url is too long")
    return cleaned


class DocumentCreate(BaseModel):
    title: str = Field(default="", max_length=500)
    content: DocumentContent | None = None
    space_id: uuid.UUID | None = None
    tag_names: list[str] = Field(default_factory=list)
    summary: str | None = Field(default=None, max_length=20_000)
    source_url: str | None = Field(default=None, max_length=2000)

    @field_validator("source_url")
    @classmethod
    def _validate_source_url(cls, value: str | None) -> str | None:
        return _clean_source_url(value)


class DocumentUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    content: DocumentContent | None = None
    space_id: uuid.UUID | None = None
    tag_names: list[str] | None = None
    summary: str | None = Field(default=None, max_length=20_000)
    source_url: str | None = Field(default=None, max_length=2000)
    archived: bool | None = None
    save_source: Literal["autosave", "manual", "session_end", "import"] = "autosave"
    expected_version: int = Field(ge=1)

    @field_validator("source_url")
    @classmethod
    def _validate_source_url(cls, value: str | None) -> str | None:
        return _clean_source_url(value)

    @model_validator(mode="after")
    def _at_least_one_change(self) -> DocumentUpdate:
        if (
            self.title is None
            and self.content is None
            and "space_id" not in self.model_fields_set
            and self.tag_names is None
            and "summary" not in self.model_fields_set
            and "source_url" not in self.model_fields_set
            and self.archived is None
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
    archived_at: datetime | None = None
    summary: str | None = None
    source_url: str | None = None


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


class TrashItem(DocumentSummary):
    deleted_at: datetime


class TrashListResponse(BaseModel):
    items: list[TrashItem]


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
    text: str = Field(default="", max_length=200_000)
    title: str | None = Field(default=None, max_length=500)
    tag_names: list[str] = Field(default_factory=list)
    source_url: str | None = Field(default=None, max_length=2000)
    space_id: uuid.UUID | None = None

    @field_validator("source_url")
    @classmethod
    def _validate_source_url(cls, value: str | None) -> str | None:
        return _clean_source_url(value)

    @model_validator(mode="after")
    def _has_content(self) -> CaptureRequest:
        if not self.text.strip() and not self.source_url:
            raise ValueError("Capture text or source_url is required")
        return self


class DocumentSummaryUpdate(BaseModel):
    summary: str = Field(default="", max_length=20_000)


class BacklinkListResponse(BaseModel):
    items: list[DocumentSummary]
