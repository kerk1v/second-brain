from __future__ import annotations

from typing import Any

TEXT_BLOCK_TYPES = {"paragraph", "heading", "codeBlock"}


def _inline_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        node_type = content.get("type")
        if node_type == "text":
            text = content.get("text")
            return text if isinstance(text, str) else ""
        if node_type == "hardBreak":
            return "\n"
        if node_type == "image":
            attrs = content.get("attrs") if isinstance(content.get("attrs"), dict) else {}
            caption = attrs.get("caption")
            return caption.strip() if isinstance(caption, str) else ""
        if node_type == "wikiLink":
            attrs = content.get("attrs") if isinstance(content.get("attrs"), dict) else {}
            title = attrs.get("title")
            if isinstance(title, str) and title.strip():
                return f"[[{title.strip()}]]"
            return ""
        if node_type == "fileAttachment":
            attrs = content.get("attrs") if isinstance(content.get("attrs"), dict) else {}
            filename = attrs.get("filename")
            return filename.strip() if isinstance(filename, str) else ""
        text = content.get("text")
        if isinstance(text, str):
            return text
        return _inline_text(content.get("content"))
    if isinstance(content, list):
        return "".join(_inline_text(item) for item in content)
    return ""


def _node_lines(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node] if node else []
    if not isinstance(node, dict):
        return []
    node_type = node.get("type")
    children = node.get("content") if isinstance(node.get("content"), list) else []
    if node_type == "text":
        text = node.get("text")
        return [text] if isinstance(text, str) and text else []
    if node_type == "hardBreak":
        return [""]
    if node_type == "image":
        attrs = node.get("attrs") if isinstance(node.get("attrs"), dict) else {}
        caption = attrs.get("caption")
        return [caption.strip()] if isinstance(caption, str) and caption.strip() else []
    if node_type == "wikiLink":
        text = _inline_text(node)
        return [text] if text else []
    if node_type == "fileAttachment":
        text = _inline_text(node)
        return [text] if text else []
    if node_type in TEXT_BLOCK_TYPES:
        text = "".join(_inline_text(child) for child in children)
        return [text] if text else []
    lines: list[str] = []
    for child in children:
        lines.extend(_node_lines(child))
    return lines


def _doc_plaintext(doc: Any) -> str:
    if not isinstance(doc, dict):
        return ""
    lines: list[str] = []
    for child in doc.get("content") if isinstance(doc.get("content"), list) else []:
        lines.extend(_node_lines(child))
    return "\n".join(line for line in lines if line)


def _legacy_block_text(block: Any) -> str:
    if isinstance(block, str):
        return block
    if not isinstance(block, dict):
        return ""
    own = _inline_text(block.get("content"))
    children = [
        _legacy_block_text(child)
        for child in (block.get("children") or [])
        if isinstance(child, (dict, str))
    ]
    parts = [part for part in [own, *children] if part]
    return "\n".join(parts)


def extract_plaintext(content: dict[str, Any]) -> str:
    if not isinstance(content, dict):
        return ""
    doc = content.get("doc")
    if isinstance(doc, dict) or content.get("schema_version") == 2:
        return _doc_plaintext(doc)
    blocks = content.get("blocks")
    if not isinstance(blocks, list):
        return ""
    parts = [_legacy_block_text(block) for block in blocks]
    return "\n".join(part for part in parts if part)
