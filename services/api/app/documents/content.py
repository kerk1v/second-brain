from __future__ import annotations

import hashlib
import json
import re
from typing import Any

WIKI_LINK_RE = re.compile(r"\[\[([^\[\]\n]{1,200})\]\]")


def content_from_plaintext(text: str) -> dict[str, Any]:
    if not text:
        return {"schema_version": 1, "blocks": []}
    blocks = []
    for line in text.split("\n"):
        blocks.append(
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": line}] if line else [],
            }
        )
    return {"schema_version": 1, "blocks": blocks}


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
