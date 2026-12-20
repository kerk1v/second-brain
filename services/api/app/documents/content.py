from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from app.documents.legacy_blocks import convert_blocks, empty_doc

WIKI_LINK_RE = re.compile(r"\[\[([^\[\]\n]{1,200})\]\]")
SCHEMA_VERSION = 2


def empty_content() -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "doc": empty_doc()}


def content_from_plaintext(text: str) -> dict[str, Any]:
    if not text:
        return empty_content()
    paragraphs: list[dict[str, Any]] = []
    for line in text.split("\n"):
        if line:
            paragraphs.append(
                {"type": "paragraph", "content": [{"type": "text", "text": line}]}
            )
        else:
            paragraphs.append({"type": "paragraph"})
    return {"schema_version": SCHEMA_VERSION, "doc": {"type": "doc", "content": paragraphs}}


def normalize_content(content: Any) -> dict[str, Any]:
    """Return a v2 ``{schema_version, doc}`` content wrapper.

    v1 BlockNote payloads/stored rows are converted best-effort; malformed
    values become an empty v2 document.
    """
    if not isinstance(content, dict):
        return empty_content()
    version = content.get("schema_version")
    doc = content.get("doc")
    if version == SCHEMA_VERSION and isinstance(doc, dict) and doc.get("type") == "doc":
        return {"schema_version": SCHEMA_VERSION, "doc": doc}
    if version == 1 or isinstance(content.get("blocks"), list):
        blocks = content.get("blocks") if isinstance(content.get("blocks"), list) else []
        return {"schema_version": SCHEMA_VERSION, "doc": convert_blocks(blocks)}
    if isinstance(doc, dict) and doc.get("type") == "doc":
        return {"schema_version": SCHEMA_VERSION, "doc": doc}
    return empty_content()


def content_hash(title: str, content: dict[str, Any]) -> str:
    payload = json.dumps(
        {"title": title, "content": content},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def derive_title(text: str, explicit: str | None = None, max_len: int = 120) -> str:
    if explicit is not None and explicit.strip():
        return explicit.strip()[:max_len]
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped[:max_len]
    return ""


def _iter_nodes(node: Any):
    if isinstance(node, dict):
        yield node
        for child in node.get("content") or []:
            yield from _iter_nodes(child)
    elif isinstance(node, list):
        for item in node:
            yield from _iter_nodes(item)


def extract_content_links(content: Any) -> list[dict[str, Any]]:
    """Extract inline wikiLink nodes from a v2 document.

    Returns ordered dicts ``{"document_id": str | None, "title": str}``,
    deduplicated by (document_id, lower title).
    """
    if not isinstance(content, dict):
        return []
    doc = content.get("doc")
    if not isinstance(doc, dict):
        return []
    result: list[dict[str, Any]] = []
    seen: set[tuple[str | None, str]] = set()
    for node in _iter_nodes(doc):
        if node.get("type") != "wikiLink":
            continue
        attrs = node.get("attrs") if isinstance(node.get("attrs"), dict) else {}
        title = attrs.get("title")
        if not isinstance(title, str):
            title = ""
        title = " ".join(title.split())[:200]
        document_id = attrs.get("documentId")
        if not isinstance(document_id, str) or not document_id.strip():
            document_id = None
        else:
            document_id = document_id.strip()
        if not title and not document_id:
            continue
        key = (document_id, title.lower())
        if key in seen:
            continue
        seen.add(key)
        result.append({"document_id": document_id, "title": title})
    return result


def extract_wiki_links(plaintext: str) -> list[str]:
    seen: set[str] = set()
    titles: list[str] = []
    for match in WIKI_LINK_RE.finditer(plaintext):
        title = match.group(1).strip()
        if not title:
            continue
        key = title.lower()
        if key in seen:
            continue
        seen.add(key)
        titles.append(title[:200])
    return titles
