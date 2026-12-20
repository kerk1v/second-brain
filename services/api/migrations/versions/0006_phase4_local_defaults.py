"""phase 4 local model settings defaults

Revision ID: 0006_phase4_local_defaults
Revises: 0005_phase4_local_models
Create Date: 2026-12-20
"""

from __future__ import annotations

from alembic import op

revision = "0006_phase4_local_defaults"
down_revision = "0005_phase4_local_models"
branch_labels = None
depends_on = None

LOCAL_EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
LOCAL_RERANK_MODEL = "ms-marco-MiniLM-L-6-v2"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE ai_workspace_settings "
        "ALTER COLUMN embedding_provider SET DEFAULT 'local', "
        "ALTER COLUMN embedding_model SET DEFAULT '" + LOCAL_EMBEDDING_MODEL + "', "
        "ALTER COLUMN embedding_dimensions SET DEFAULT 384, "
        "ALTER COLUMN rerank_provider SET DEFAULT 'local', "
        "ALTER COLUMN rerank_model SET DEFAULT '" + LOCAL_RERANK_MODEL + "'"
    )
    op.execute(
        f"""
        UPDATE ai_workspace_settings
        SET embedding_provider = COALESCE(embedding_provider, 'local'),
            embedding_model = COALESCE(embedding_model, '{LOCAL_EMBEDDING_MODEL}'),
            embedding_dimensions = COALESCE(embedding_dimensions, 384),
            rerank_provider = COALESCE(rerank_provider, 'local'),
            rerank_model = COALESCE(rerank_model, '{LOCAL_RERANK_MODEL}')
        WHERE embedding_provider IS NULL OR embedding_model IS NULL
           OR rerank_provider IS NULL OR rerank_model IS NULL
        """
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE ai_workspace_settings "
        "ALTER COLUMN embedding_provider DROP DEFAULT, "
        "ALTER COLUMN embedding_model DROP DEFAULT, "
        "ALTER COLUMN embedding_dimensions SET DEFAULT 1536, "
        "ALTER COLUMN rerank_provider DROP DEFAULT, "
        "ALTER COLUMN rerank_model DROP DEFAULT"
    )
