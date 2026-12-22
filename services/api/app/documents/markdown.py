"""ProseMirror v2 document to Markdown conversion for note export (PARA/CODE)."""

from __future__ import annotations

from typing import Any


def _text(node: dict[str, Any]) -> str:
    text = str(node.get("text") or "")
    for mark in node.get("marks") or []:
        if not isinstance(mark, dict):
            continue
        kind = mark.get("type")
        if kind == "bold":
            text = f"**{text}**"
        elif kind == "italic":
            text = f"*{text}*"
        elif kind == "strike":
            text = f"~~{text}~~"
        elif kind == "code":
            text = f"`{text}`"
        elif kind == "highlight":
            text = f"=={text}=="
        elif kind == "link":
            href = (mark.get("attrs") or {}).get("href")
            if href:
                text = f"[{text}]({href})"
    return text


def _inline(nodes: list[Any]) -> str:
    out: list[str] = []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        kind = node.get("type")
        if kind == "text":
            out.append(_text(node))
        elif kind == "hardBreak":
            out.append("  \n")
        elif kind == "wikiLink":
            attrs = node.get("attrs") or {}
            out.append(f"[[{attrs.get('title') or 'Untitled'}]]")
        elif kind == "image":
            attrs = node.get("attrs") or {}
            caption = str(attrs.get("caption") or "").strip()
            alt = str(attrs.get("alt") or attrs.get("title") or "image")
            out.append(f"![{alt}](attachment:{attrs.get('attachmentId') or ''})")
            if caption:
                out.append(f"\n\n*{caption}*")
        elif kind == "fileAttachment":
            attrs = node.get("attrs") or {}
            filename = str(attrs.get("filename") or "file").strip() or "file"
            out.append(f"[{filename}](attachment:{attrs.get('attachmentId') or ''})")
        else:
            if isinstance(node.get("content"), list):
                out.append(_inline(node["content"]))
    return "".join(out)


def _block(node: dict[str, Any], indent: str = "") -> str:
    kind = node.get("type")
    content = node.get("content") if isinstance(node.get("content"), list) else []
    if kind == "paragraph":
        return indent + _inline(content)
    if kind == "heading":
        level = int((node.get("attrs") or {}).get("level") or 1)
        level = max(1, min(6, level))
        return f"{'#' * level} {_inline(content)}"
    if kind == "blockquote":
        inner = "\n\n".join(filter(None, (_block(child, "") for child in content)))
        return "\n".join(f"> {line}" if line else ">" for line in inner.split("\n"))
    if kind == "codeBlock":
        code = "".join(
            str(child.get("text") or "") for child in content if isinstance(child, dict)
        )
        return f"```\n{code}\n```"
    if kind == "horizontalRule":
        return "---"
    if kind in ("bulletList", "orderedList", "taskList"):
        lines: list[str] = []
        counter = 1
        for item in content:
            if not isinstance(item, dict):
                continue
            item_children = item.get("content") if isinstance(item.get("content"), list) else []
            body = "\n".join(filter(None, (_block(child, "") for child in item_children)))
            if kind == "orderedList":
                prefix = f"{counter}. "
                counter += 1
            elif kind == "taskList":
                checked = bool((item.get("attrs") or {}).get("checked"))
                prefix = f"- [{'x' if checked else ' '}] "
            else:
                prefix = "- "
            first, *rest = body.split("\n") if body else [""]
            lines.append(prefix + first)
            lines.extend("  " + line for line in rest)
        return "\n".join(lines)
    if kind in ("listItem", "taskItem"):
        return "\n".join(filter(None, (_block(child, "") for child in content)))
    if kind == "doc":
        return "\n\n".join(filter(None, (_block(child, "") for child in content)))
    return _inline(content)


def document_to_markdown(
    *,
    title: str,
    content: dict[str, Any],
    summary: str | None = None,
    source_url: str | None = None,
) -> str:
    doc = content.get("doc") if isinstance(content, dict) else None
    parts: list[str] = [f"# {title.strip() or 'Untitled'}"]
    if summary and summary.strip():
        parts.append(f"> **Summary:** {summary.strip()}")
    if source_url:
        parts.append(f"Source: <{source_url}>")
    body = _block(doc) if isinstance(doc, dict) else ""
    if body.strip():
        parts.append(body.strip())
    return "\n\n".join(parts).rstrip() + "\n"
