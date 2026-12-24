from __future__ import annotations

import os
import re
import unicodedata
from pathlib import PurePosixPath

# Canonical MIME type -> default extension. The allowlist is explicit: no
# executables, archives, calendars, contacts or e-mail files (ADR 0050).
ALLOWED_MIME_TYPES: dict[str, str] = {
    # Inline-displayable raster images (also insertable in the editor)
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/avif": ".avif",
    "image/bmp": ".bmp",
    # Images rendered as file cards
    "image/heic": ".heic",
    "image/heif": ".heif",
    "image/tiff": ".tiff",
    # Documents
    "application/pdf": ".pdf",
    "text/plain": ".txt",
    "text/markdown": ".md",
    "text/csv": ".csv",
    "application/json": ".json",
    "application/xml": ".xml",
    "application/rtf": ".rtf",
    "application/epub+zip": ".epub",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
    "application/vnd.oasis.opendocument.text": ".odt",
    "application/vnd.oasis.opendocument.spreadsheet": ".ods",
    "application/vnd.oasis.opendocument.presentation": ".odp",
    "application/vnd.apple.pages": ".pages",
    "application/vnd.apple.numbers": ".numbers",
    "application/vnd.apple.keynote": ".key",
    # Audio (file cards only)
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/wav": ".wav",
    "audio/ogg": ".ogg",
    "audio/flac": ".flac",
    # Video (file cards only; the 100 MB attachment limit applies)
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/quicktime": ".mov",
    # Downloadable-only active content (never served inline)
    "image/svg+xml": ".svg",
    "text/html": ".html",
}

# Extra filename extensions that map to an allowed canonical type. Source
# code is stored as text/plain so browsers never treat it as active content.
EXTENSION_MIME_TYPES: dict[str, str] = {
    **{ext: mime for mime, ext in ALLOWED_MIME_TYPES.items()},
    ".jpeg": "image/jpeg",
    ".markdown": "text/markdown",
    ".tif": "image/tiff",
    ".htm": "text/html",
    ".keynote": "application/vnd.apple.keynote",
    ".py": "text/plain",
    ".ts": "text/plain",
    ".js": "text/plain",
    ".go": "text/plain",
    ".rs": "text/plain",
    ".java": "text/plain",
    ".c": "text/plain",
    ".h": "text/plain",
    ".sql": "text/plain",
    ".yml": "text/plain",
    ".yaml": "text/plain",
    ".toml": "text/plain",
    ".sh": "text/plain",
    ".css": "text/plain",
}

GENERIC_CONTENT_TYPES = frozenset({"", "application/octet-stream"})

# Types that preview generation understands (Pillow decodes all of these).
IMAGE_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "image/avif",
    "image/bmp",
}
# Types safe to serve inline from the app origin.
INLINE_IMAGE_MIME_TYPES = IMAGE_MIME_TYPES | {"image/avif", "image/bmp"}
INLINE_DISPLAY_MIME_TYPES = INLINE_IMAGE_MIME_TYPES | {"application/pdf"}
# Types that could execute scripts if a browser rendered them inline.
ACTIVE_CONTENT_MIME_TYPES = {"image/svg+xml", "text/html"}

# Plain-text formats carry no executable/container payload and are skipped by
# malware scanning. Everything else in the allowlist can embed macros,
# scripts, exploits or active content and is scanned by ClamAV (ADR 0064).
TEXT_ONLY_MIME_TYPES = frozenset({"text/plain", "text/markdown", "text/csv", "application/json"})
SCANNABLE_MIME_TYPES = frozenset(ALLOWED_MIME_TYPES) - TEXT_ONLY_MIME_TYPES


def is_scannable_content_type(value: str) -> bool:
    return normalize_content_type(value) in SCANNABLE_MIME_TYPES


_UNSAFE_RE = re.compile(r"[^A-Za-z0-9._ -]+")


def normalize_content_type(value: str) -> str:
    return value.split(";", 1)[0].strip().lower()


def is_allowed_content_type(value: str) -> bool:
    return normalize_content_type(value) in ALLOWED_MIME_TYPES


def resolve_content_type(content_type: str | None, filename: str) -> str | None:
    """Resolve the canonical MIME type or return None when not allowed.

    An explicit allowed type wins. Empty or generic
    (``application/octet-stream``) types fall back to the filename extension,
    because browsers report empty types for code files and several document
    formats. Explicitly disallowed types are rejected.
    """
    normalized = normalize_content_type(content_type or "")
    if normalized in ALLOWED_MIME_TYPES:
        return normalized
    if normalized not in GENERIC_CONTENT_TYPES:
        return None
    suffix = PurePosixPath(filename.replace("\\", "/")).suffix.lower()
    return EXTENSION_MIME_TYPES.get(suffix)


_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]+")
_SPACES_RE = re.compile(r"\s+")


def _truncate(name: str, limit: int = 200) -> str:
    if len(name) <= limit:
        return name
    stem, ext = os.path.splitext(name)
    return stem[: limit - len(ext)] + ext


def sanitize_display_filename(filename: str) -> str:
    """Human-visible attachment name: keeps accents, umlauts and other
    Unicode, but strips paths, control characters and surrounding whitespace.
    """
    base = PurePosixPath(filename.replace("\\", "/")).name
    base = os.path.basename(base)
    cleaned = unicodedata.normalize("NFC", base)
    cleaned = _CONTROL_CHARS_RE.sub("", cleaned)
    cleaned = _SPACES_RE.sub(" ", cleaned).strip(" .")
    if not cleaned:
        cleaned = "file"
    return _truncate(cleaned)


_TRANSLITERATIONS = str.maketrans(
    {
        "ß": "ss",
        "ẞ": "SS",
        "æ": "ae",
        "Æ": "Ae",
        "œ": "oe",
        "Œ": "Oe",
        "ø": "o",
        "Ø": "O",
        "ł": "l",
        "Ł": "L",
        "đ": "d",
        "Đ": "D",
        "ð": "d",
        "Ð": "D",
        "þ": "th",
        "Þ": "Th",
        "ı": "i",
        "ħ": "h",
    }
)


def _split_extension(name: str) -> tuple[str, str]:
    dot = name.rfind(".")
    if dot <= 0:
        return "", name
    return name[:dot], name[dot:]


def fold_ascii(value: str) -> str:
    """Fold Unicode to ASCII: decompose accents, transliterate special letters."""
    folded = unicodedata.normalize("NFKD", value)
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    folded = folded.translate(_TRANSLITERATIONS)
    ascii_name = folded.encode("ascii", "ignore").decode("ascii")
    return _SPACES_RE.sub(" ", ascii_name).strip()


def sanitize_filename(filename: str) -> str:
    """ASCII-safe name for object storage keys.

    Accents and other diacritics are folded to their base letter (so
    ``résumé.pdf`` becomes ``resume.pdf``) and remaining non-ASCII or unsafe
    characters become underscores; the extension is kept even when the stem
    has no ASCII characters (``日本語.pdf`` -> ``file.pdf``). The display name
    stored on the attachment keeps the original characters.
    """
    display = sanitize_display_filename(filename)
    ascii_name = fold_ascii(display)
    stem, ext = _split_extension(ascii_name)
    stem = _SPACES_RE.sub(" ", stem).strip()
    cleaned_stem = _UNSAFE_RE.sub("_", stem.replace(" ", "_"))
    cleaned_stem = re.sub(r"_+", "_", cleaned_stem).strip("._")
    if not cleaned_stem:
        cleaned_stem = "file"
    cleaned_ext = ext if 1 < len(ext) <= 16 else ""
    cleaned_ext = re.sub(r"[^A-Za-z0-9.]", "", cleaned_ext)
    if cleaned_ext == ".":
        cleaned_ext = ""
    return _truncate(cleaned_stem + cleaned_ext)


def attachment_s3_key(tenant_id: str, attachment_id: str, filename: str) -> str:
    return f"tenant/{tenant_id}/attachments/{attachment_id}/original/{sanitize_filename(filename)}"


def preview_s3_key(tenant_id: str, attachment_id: str) -> str:
    return f"tenant/{tenant_id}/attachments/{attachment_id}/previews/512.png"
