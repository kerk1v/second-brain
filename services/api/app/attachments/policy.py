from __future__ import annotations

import os
import re
from pathlib import PurePosixPath

ALLOWED_MIME_TYPES: dict[str, str] = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
    "text/plain": ".txt",
    "text/markdown": ".md",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
    "application/vnd.oasis.opendocument.text": ".odt",
    "application/vnd.oasis.opendocument.spreadsheet": ".ods",
    "application/vnd.oasis.opendocument.presentation": ".odp",
}

IMAGE_MIME_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}
INLINE_DISPLAY_MIME_TYPES = IMAGE_MIME_TYPES | {"application/pdf"}
_UNSAFE_RE = re.compile(r"[^A-Za-z0-9._ -]+")


def normalize_content_type(value: str) -> str:
    return value.split(";", 1)[0].strip().lower()


def is_allowed_content_type(value: str) -> bool:
    return normalize_content_type(value) in ALLOWED_MIME_TYPES


def sanitize_filename(filename: str) -> str:
    base = PurePosixPath(filename.replace("\\", "/")).name
    base = os.path.basename(base)
    cleaned = _UNSAFE_RE.sub("_", base).strip(" .")
    if not cleaned:
        cleaned = "file"
    if len(cleaned) > 200:
        stem, ext = os.path.splitext(cleaned)
        cleaned = stem[: 200 - len(ext)] + ext
    return cleaned


def attachment_s3_key(tenant_id: str, attachment_id: str, filename: str) -> str:
    return f"tenant/{tenant_id}/attachments/{attachment_id}/original/{sanitize_filename(filename)}"


def preview_s3_key(tenant_id: str, attachment_id: str) -> str:
    return f"tenant/{tenant_id}/attachments/{attachment_id}/previews/512.png"
