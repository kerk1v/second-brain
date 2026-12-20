from __future__ import annotations

import uuid

from app.documents.content import content_from_plaintext, normalize_content
from app.documents.legacy_blocks import convert_blocks
from app.documents.plaintext import extract_plaintext
from tests.helpers import auth_headers, seed_membership, seed_tenant, seed_user

BOLD_LINK_BLOCKS = [
    {
        "type": "heading",
        "props": {"level": 2},
        "content": [{"type": "text", "text": "Title"}],
    },
    {
        "type": "bulletListItem",
        "content": [{"type": "text", "text": "one"}],
        "children": [{"type": "paragraph", "content": [{"type": "text", "text": "child"}]}],
    },
    {"type": "bulletListItem", "content": [{"type": "text", "text": "two"}]},
    {
        "type": "checkListItem",
        "props": {"checked": True},
        "content": [{"type": "text", "text": "done"}],
    },
    {
        "type": "image",
        "props": {"url": "https://example.test/pic.png", "caption": "cap"},
    },
    {
        "type": "codeBlock",
        "props": {"language": "python"},
        "content": [{"type": "text", "text": "print(1)"}],
    },
    {"type": "quote", "content": [{"type": "text", "text": "quoted"}]},
    {"type": "divider"},
    {
        "type": "paragraph",
        "content": [
            {"type": "text", "text": "bold ", "styles": {"bold": True}},
            {
                "type": "link",
                "href": "https://example.test",
                "content": [{"type": "text", "text": "link"}],
            },
        ],
    },
]


def test_convert_blocks_to_prosemirror_document() -> None:
    doc = convert_blocks(BOLD_LINK_BLOCKS)
    assert doc["type"] == "doc"
    nodes = doc["content"]
    assert nodes[0] == {
        "type": "heading",
        "attrs": {"level": 2},
        "content": [{"type": "text", "text": "Title"}],
    }
    assert nodes[1]["type"] == "bulletList"
    assert len(nodes[1]["content"]) == 2
    assert nodes[1]["content"][0]["type"] == "listItem"
    assert [child["type"] for child in nodes[1]["content"][0]["content"]] == [
        "paragraph",
        "paragraph",
    ]
    assert nodes[1]["content"][0]["content"][1]["content"][0]["text"] == "child"
    assert nodes[2]["type"] == "taskList"
    assert nodes[2]["content"][0]["type"] == "taskItem"
    assert nodes[2]["content"][0]["attrs"] == {"checked": True}
    image_paragraph = nodes[3]
    assert image_paragraph["content"][0]["type"] == "image"
    assert image_paragraph["content"][0]["attrs"]["src"] == "https://example.test/pic.png"
    assert image_paragraph["content"][0]["attrs"]["alt"] == "cap"
    assert nodes[4] == {
        "type": "codeBlock",
        "attrs": {"language": "python"},
        "content": [{"type": "text", "text": "print(1)"}],
    }
    assert nodes[5]["type"] == "blockquote"
    assert nodes[6] == {"type": "horizontalRule"}
    paragraph = nodes[7]["content"]
    assert paragraph[0]["marks"] == [{"type": "bold"}]
    assert paragraph[1]["text"] == "link"
    assert paragraph[1]["marks"][0]["type"] == "link"
    assert paragraph[1]["marks"][0]["attrs"]["href"] == "https://example.test"


def test_convert_blocks_edge_cases_degrade_readable_text() -> None:
    assert convert_blocks([]) == {"type": "doc", "content": [{"type": "paragraph"}]}
    assert convert_blocks("nonsense") == {"type": "doc", "content": [{"type": "paragraph"}]}
    table = {
        "type": "table",
        "content": {
            "rows": [
                {"cells": [[{"type": "text", "text": "A"}], [{"type": "text", "text": "B"}]]},
                {"cells": [[{"type": "text", "text": "1"}], [{"type": "text", "text": "2"}]]},
            ]
        },
    }
    doc = convert_blocks([table, {"type": "mystery", "content": "kept text"}])
    texts = [extract_plaintext({"schema_version": 2, "doc": node}) for node in doc["content"]]
    assert texts == ["A | B", "1 | 2", "kept text"]
    image_with_id = {
        "type": "image",
        "props": {"attachmentId": "att-1", "caption": "inline"},
    }
    doc2 = convert_blocks([image_with_id])
    attrs = doc2["content"][0]["content"][0]["attrs"]
    assert attrs["attachmentId"] == "att-1"
    assert attrs["src"] is None


def test_extract_plaintext_v2_nested_nodes_and_hard_break() -> None:
    content = {
        "schema_version": 2,
        "doc": {
            "type": "doc",
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {"type": "text", "text": "Hello "},
                        {"type": "text", "text": "world"},
                        {"type": "hardBreak"},
                        {"type": "text", "text": "next"},
                    ],
                },
                {
                    "type": "bulletList",
                    "content": [
                        {
                            "type": "listItem",
                            "content": [
                                {"type": "paragraph", "content": [{"type": "text", "text": "item"}]}
                            ],
                        }
                    ],
                },
                {
                    "type": "paragraph",
                    "content": [
                        {
                            "type": "image",
                            "attrs": {"src": None, "attachmentId": "a1", "alt": "ignored"},
                        }
                    ],
                },
            ],
        },
    }
    assert extract_plaintext(content) == "Hello world\nnext\nitem"
    assert extract_plaintext({"schema_version": 2, "doc": {"type": "doc", "content": []}}) == ""
    assert extract_plaintext({}) == ""


def test_normalize_content_accepts_v1_v2_and_invalid() -> None:
    v1 = {
        "schema_version": 1,
        "blocks": [{"type": "paragraph", "content": [{"type": "text", "text": "hello"}]}],
    }
    converted = normalize_content(v1)
    assert converted["schema_version"] == 2
    assert converted["doc"]["content"][0]["content"][0]["text"] == "hello"
    passthrough = {"schema_version": 2, "doc": {"type": "doc", "content": []}}
    assert normalize_content(passthrough) == passthrough
    assert normalize_content({"schema_version": 2, "blocks": []}) == {
        "schema_version": 2,
        "doc": {"type": "doc", "content": [{"type": "paragraph"}]},
    }
    assert normalize_content("nope")["schema_version"] == 2
    plain = content_from_plaintext("line one\nline two")
    assert extract_plaintext(plain) == "line one\nline two"
    assert content_from_plaintext("")["doc"]["content"] == [{"type": "paragraph"}]


async def _setup(client, admin_engine):
    suffix = uuid.uuid4().hex[:8]
    email = f"editor-{suffix}@example.test"
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(admin_engine, name="Editor", slug=f"ed-{suffix}")
    await seed_membership(admin_engine, tenant_id, user_id, "owner")
    headers = await auth_headers(client, email)
    return tenant_id, headers


async def test_api_accepts_v1_payload_and_returns_v2_documents(client, admin_engine) -> None:
    tenant_id, headers = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/documents"

    legacy = {
        "schema_version": 1,
        "blocks": [
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": "Legacy [[Target]] please"}],
            }
        ],
    }
    created = await client.post(
        base, json={"title": "Legacy payload", "content": legacy}, headers=headers
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["content"]["schema_version"] == 2
    first_paragraph = body["content"]["doc"]["content"][0]
    assert first_paragraph["content"][0]["text"] == "Legacy [[Target]] please"
    assert body["plaintext"] == "Legacy [[Target]] please"
    doc_id = body["id"]

    v2_doc = {
        "type": "doc",
        "content": [
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": "Native ", "marks": [{"type": "bold"}]}],
            },
            {"type": "paragraph", "content": [{"type": "text", "text": "second"}]},
        ],
    }
    patched = await client.patch(
        f"{base}/{doc_id}",
        json={"content": {"schema_version": 2, "doc": v2_doc}, "expected_version": 1},
        headers=headers,
    )
    assert patched.status_code == 200, patched.text
    patched_body = patched.json()
    assert patched_body["content"]["doc"] == v2_doc
    assert patched_body["plaintext"] == "Native \nsecond"

    # v2 without a valid doc is rejected; v2 containing blocks is rejected.
    for invalid in (
        {"schema_version": 2},
        {"schema_version": 2, "blocks": []},
        {"schema_version": 2, "doc": {"type": "paragraph"}},
        {"schema_version": 1},
    ):
        bad = await client.post(
            base, json={"title": "Bad", "content": invalid}, headers=headers
        )
        assert bad.status_code == 422, invalid

    version = await client.get(f"{base}/{doc_id}/versions/2", headers=headers)
    assert version.status_code == 200
    assert version.json()["content"]["doc"] == v2_doc

    restored = await client.post(
        f"{base}/{doc_id}/versions/1/restore",
        json={"expected_version": 2},
        headers=headers,
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["content"]["schema_version"] == 2
    assert restored.json()["plaintext"] == "Legacy [[Target]] please"


async def test_graph_and_search_work_on_v2_content(client, admin_engine) -> None:
    tenant_id, headers = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}"
    target = await client.post(
        f"{base}/documents",
        json={
            "title": "Target Note",
            "content": {"schema_version": 2, "doc": {"type": "doc", "content": [
                {"type": "paragraph", "content": [{"type": "text", "text": "target body"}]}
            ]}},
        },
        headers=headers,
    )
    assert target.status_code == 201
    source = await client.post(
        f"{base}/documents",
        json={
            "title": "Source Note",
            "content": {"schema_version": 2, "doc": {"type": "doc", "content": [
                {
                    "type": "paragraph",
                    "content": [{"type": "text", "text": "Links to [[Target Note]]"}],
                }
            ]}},
        },
        headers=headers,
    )
    assert source.status_code == 201
    graph = await client.get(
        f"{base}/graph",
        params={"scope": "local", "document_id": source.json()["id"]},
        headers=headers,
    )
    assert graph.status_code == 200
    titles = {node["title"] for node in graph.json()["nodes"]}
    assert {"Source Note", "Target Note"} <= titles
    search = await client.get(f"{base}/search", params={"q": "target"}, headers=headers)
    assert search.status_code == 200
    assert search.json()["total"] >= 1
