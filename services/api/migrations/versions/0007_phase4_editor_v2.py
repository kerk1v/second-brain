"""phase 4 editor v2: convert BlockNote v1 content to ProseMirror v2 documents

Revision ID: 0007_phase4_editor_v2
Revises: 0006_phase4_local_defaults
Create Date: 2026-12-20
"""

from __future__ import annotations

import json
from typing import Any

import sqlalchemy as sa
from alembic import op

from app.documents.content import content_hash
from app.documents.legacy_blocks import convert_blocks, empty_doc
from app.documents.plaintext import extract_plaintext

revision = "0007_phase4_editor_v2"
down_revision = "0006_phase4_local_defaults"
branch_labels = None
depends_on = None


def _convert_content(content: Any) -> dict[str, Any]:
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except json.JSONDecodeError:
            content = {}
    if not isinstance(content, dict):
        return {"schema_version": 2, "doc": empty_doc()}
    if content.get("schema_version") == 2 and isinstance(content.get("doc"), dict):
        return content
    blocks = content.get("blocks")
    if isinstance(blocks, list):
        return {"schema_version": 2, "doc": convert_blocks(blocks)}
    return {"schema_version": 2, "doc": empty_doc()}


def upgrade() -> None:
    bind = op.get_bind()

    doc_rows = bind.execute(
        sa.text(
            "select id, tenant_id, title, content::text as content_text from documents"
        )
    ).mappings().all()
    for row in doc_rows:
        converted = _convert_content(row["content_text"])
        plaintext = extract_plaintext(converted)
        digest = content_hash(row["title"], converted)
        bind.execute(
            sa.text(
                "update documents set content = cast(:content as jsonb), "
                "plaintext = :plaintext, content_hash = :digest where id = :id"
            ),
            {
                "content": json.dumps(converted, ensure_ascii=False),
                "plaintext": plaintext,
                "digest": digest,
                "id": row["id"],
            },
        )

    version_rows = bind.execute(
        sa.text(
            "select id, title, content::text as content_text from document_versions"
        )
    ).mappings().all()
    for row in version_rows:
        converted = _convert_content(row["content_text"])
        plaintext = extract_plaintext(converted)
        digest = content_hash(row["title"], converted)
        bind.execute(
            sa.text(
                "update document_versions set content = cast(:content as jsonb), "
                "plaintext = :plaintext, content_hash = :digest where id = :id"
            ),
            {
                "content": json.dumps(converted, ensure_ascii=False),
                "plaintext": plaintext,
                "digest": digest,
                "id": row["id"],
            },
        )

    # BlockNote Yjs XML state is incompatible with the ProseMirror binding;
    # rooms re-seed from the converted documents.
    op.execute("DELETE FROM realtime_document_states")


def downgrade() -> None:
    # Content conversion to v2 is one-way; legacy v1 rows are gone.
    pass
