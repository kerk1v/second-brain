"""Convert legacy BlockNote blocks (schema_version 1) to ProseMirror JSON (v2).

Used for request-level compatibility and by migration 0007. The converter is
best-effort: unknown block types degrade to readable paragraph text so no note
content is lost.
"""

from __future__ import annotations

from typing import Any

LIST_TYPES = {
    "bulletListItem": ("bulletList", "listItem"),
    "numberedListItem": ("orderedList", "listItem"),
    "checkListItem": ("taskList", "taskItem"),
}


def empty_doc() -> dict[str, Any]:
    return {"type": "doc", "content": [{"type": "paragraph"}]}


def _text_node(text: str, marks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    node: dict[str, Any] = {"type": "text", "text": text}
    if marks:
        node["marks"] = marks
    return node


def _inline_items(items: Any) -> list[dict[str, Any]]:
    if isinstance(items, str):
        return [_text_node(items)] if items else []
    if not isinstance(items, list):
        return []
    result: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, str):
            if item:
                result.append(_text_node(item))
            continue
        if not isinstance(item, dict):
            continue
        item_type = item.get("type")
        if item_type == "text":
            text = item.get("text")
            if not isinstance(text, str) or not text:
                continue
            marks: list[dict[str, Any]] = []
            styles = item.get("styles") if isinstance(item.get("styles"), dict) else {}
            for key, mark in (
                ("bold", "bold"),
                ("italic", "italic"),
                ("underline", "underline"),
                ("strike", "strike"),
                ("code", "code"),
            ):
                if styles.get(key):
                    marks.append({"type": mark})
            result.append(_text_node(text, marks))
        elif item_type == "link":
            href = item.get("href")
            inner = _inline_items(item.get("content"))
            if href:
                for node in inner:
                    if not node.get("type") == "text":
                        continue
                    marks = [*node.get("marks", []), {
                        "type": "link",
                        "attrs": {
                            "href": href,
                            "target": "_blank",
                            "rel": "noopener noreferrer nofollow",
                        },
                    }]
                    node["marks"] = marks
            result.extend(inner)
        elif item_type in ("mention", "wikilink"):
            label = item.get("name") or item.get("title") or item.get("id") or ""
            text = item.get("text") or (str(label) if label else "")
            if text:
                result.append(_text_node(str(text)))
        else:
            content = item.get("content")
            nested = _inline_items(content) if isinstance(content, list) else []
            if nested:
                result.extend(nested)
            else:
                text = item.get("text")
                if isinstance(text, str) and text:
                    result.append(_text_node(text))
    return result


def _inline_text(items: Any) -> str:
    return "".join(node.get("text", "") for node in _inline_items(items))


def _paragraph(content: Any) -> dict[str, Any]:
    inline = _inline_items(content)
    if inline:
        return {"type": "paragraph", "content": inline}
    return {"type": "paragraph"}


def _children(block: dict[str, Any]) -> list[dict[str, Any]]:
    children = block.get("children")
    if not isinstance(children, list):
        return []
    return [item for item in children if isinstance(item, dict)]


def _convert_children(block: dict[str, Any]) -> list[dict[str, Any]]:
    return _convert_block_list(_children(block))


def _list_item_node(block: dict[str, Any], item_type: str) -> dict[str, Any]:
    content = [_paragraph(block.get("content"))]
    content.extend(_convert_children(block))
    node: dict[str, Any] = {"type": item_type, "content": content}
    if item_type == "taskItem":
        props = block.get("props") if isinstance(block.get("props"), dict) else {}
        node["attrs"] = {"checked": bool(props.get("checked"))}
    return node


def _list_group(kind: str, blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    list_type, item_type = LIST_TYPES[kind]
    items = [_list_item_node(block, item_type) for block in blocks]
    return [{"type": list_type, "content": items}]


def _table_blocks(block: dict[str, Any]) -> list[dict[str, Any]]:
    content = block.get("content")
    rows: list[Any] = []
    if isinstance(content, dict):
        rows = content.get("rows") if isinstance(content.get("rows"), list) else []
    elif isinstance(content, list):
        rows = content
    result: list[dict[str, Any]] = []
    for row in rows:
        cells = row.get("cells") if isinstance(row, dict) else None
        if not isinstance(cells, list):
            continue
        parts: list[str] = []
        for cell in cells:
            cell_inline = _inline_text(cell if isinstance(cell, list) else [])
            parts.append(cell_inline)
        text = " | ".join(part for part in parts if part).strip()
        result.append(_paragraph(text))
    if not result:
        result.append(_paragraph(block.get("content")))
    return result


def _convert_block(block: dict[str, Any]) -> list[dict[str, Any]]:
    block_type = block.get("type") or "paragraph"
    props = block.get("props") if isinstance(block.get("props"), dict) else {}
    content = block.get("content")

    if block_type == "heading":
        level = props.get("level", 1)
        try:
            level = int(level)
        except (TypeError, ValueError):
            level = 1
        level = max(1, min(6, level))
        inline = _inline_items(content)
        node: dict[str, Any] = {"type": "heading", "attrs": {"level": level}}
        if inline:
            node["content"] = inline
        return [node]
    if block_type == "codeBlock":
        language = props.get("language")
        text = _inline_text(content) if not isinstance(content, str) else content
        node = {"type": "codeBlock", "attrs": {"language": language}}
        if text:
            node["content"] = [{"type": "text", "text": text}]
        return [node]
    if block_type == "quote":
        node = {"type": "blockquote"}
        paragraph = _paragraph(content)
        children = _convert_children(block)
        node["content"] = [paragraph, *children] if children else [paragraph]
        return [node]
    if block_type == "divider":
        return [{"type": "horizontalRule"}]
    if block_type == "image":
        url = props.get("url") or props.get("src") or ""
        caption = props.get("caption")
        if not isinstance(caption, str):
            caption = ""
        attrs = {
            "src": str(url) if url else None,
            "attachmentId": props.get("attachmentId") or props.get("attachment_id"),
            "alt": caption or str(props.get("name") or ""),
            "title": caption or None,
        }
        return [{"type": "paragraph", "content": [{"type": "image", "attrs": attrs}]}]
    if block_type == "file":
        name = props.get("name") or props.get("filename") or ""
        url = props.get("url") or ""
        text = " ".join(part for part in (str(name), str(url)) if part)
        return [_paragraph(text)]
    if block_type == "table":
        return _table_blocks(block)
    if block_type == "toggleListItem":
        node = {"type": "paragraph", "content": _inline_items(content)}
        if not node.get("content"):
            node.pop("content", None)
        return [node, *_convert_children(block)]
    # paragraph, list items handled by caller, and unknown block types
    paragraph = _paragraph(content)
    children = _convert_children(block)
    return [paragraph, *children] if children else [paragraph]


def _convert_block_list(blocks: Any) -> list[dict[str, Any]]:
    if not isinstance(blocks, list):
        return []
    result: list[dict[str, Any]] = []
    index = 0
    total = len(blocks)
    while index < total:
        block = blocks[index]
        if not isinstance(block, dict):
            index += 1
            continue
        block_type = block.get("type") or "paragraph"
        if block_type in LIST_TYPES:
            group_type = block_type
            group: list[dict[str, Any]] = []
            while index < total:
                candidate = blocks[index]
                if not isinstance(candidate, dict):
                    break
                if (candidate.get("type") or "paragraph") != group_type:
                    break
                group.append(candidate)
                index += 1
            result.extend(_list_group(group_type, group))
            continue
        result.extend(_convert_block(block))
        index += 1
    return result


def convert_blocks(blocks: Any) -> dict[str, Any]:
    """Convert a BlockNote block list into a ProseMirror doc node."""
    converted = _convert_block_list(blocks)
    return {"type": "doc", "content": converted or [{"type": "paragraph"}]}
