from __future__ import annotations

from typing import Any


def _inline_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        text = content.get("text")
        if isinstance(text, str):
            return text
        return _inline_text(content.get("content"))
    if isinstance(content, list):
        return "".join(_inline_text(item) for item in content)
    return ""


def _block_text(block: Any) -> str:
    if isinstance(block, str):
        return block
    if not isinstance(block, dict):
        return ""
    own = _inline_text(block.get("content"))
    children = [
        _block_text(child)
        for child in (block.get("children") or [])
        if isinstance(child, (dict, str))
    ]
    parts = [part for part in [own, *children] if part]
    return "\n".join(parts)


def extract_plaintext(content: dict[str, Any]) -> str:
    blocks = content.get("blocks") if isinstance(content, dict) else None
    if not isinstance(blocks, list):
        return ""
    parts = [_block_text(block) for block in blocks]
    return "\n".join(part for part in parts if part)
