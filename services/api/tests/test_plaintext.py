from __future__ import annotations

import uuid

from app.documents.plaintext import extract_plaintext
from app.ids import new_uuid7


def test_extract_plaintext_nested_blocks() -> None:
    content = {
        "schema_version": 1,
        "blocks": [
            {"type": "heading", "content": [{"type": "text", "text": "Title"}]},
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "Hello "},
                    {"type": "text", "text": "world"},
                ],
            },
            {
                "type": "bulletListItem",
                "content": "plain string content",
                "children": [{"type": "paragraph", "content": [{"type": "text", "text": "child"}]}],
            },
            {
                "type": "paragraph",
                "content": [{"type": "link", "content": [{"type": "text", "text": "linked"}]}],
            },
        ],
    }
    assert extract_plaintext(content) == ("Title\nHello world\nplain string content\nchild\nlinked")


def test_extract_plaintext_handles_empty_and_invalid() -> None:
    assert extract_plaintext({"schema_version": 1, "blocks": []}) == ""
    assert extract_plaintext({}) == ""


def test_new_uuid7_shape() -> None:
    value = new_uuid7()
    assert isinstance(value, uuid.UUID)
    assert value.version == 7
    assert value.variant == uuid.RFC_4122
