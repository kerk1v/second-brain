"""local tag suggestions: cached tag-name embeddings

Revision ID: 0014_tag_suggestions
Revises: 0013_attachment_summary
Create Date: 2026-12-22
"""

from __future__ import annotations

from alembic import op

revision = "0014_tag_suggestions"
down_revision = "0013_attachment_summary"
branch_labels = None
depends_on = None

TENANT_TABLES = ("tag_embeddings",)


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE tag_embeddings (
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          tag_id uuid NOT NULL,
          model text NOT NULL,
          dimensions integer NOT NULL DEFAULT 384,
          embedding vector(384) NOT NULL,
          source_hash text NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (tenant_id, tag_id, model),
          FOREIGN KEY (tenant_id, tag_id) REFERENCES tags (tenant_id, id)
            ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX tag_embeddings_tenant_model_idx "
        "ON tag_embeddings (tenant_id, model)"
    )
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (
              tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
              OR current_setting('app.operator', true) = 'true'
            )
            WITH CHECK (
              tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
              OR current_setting('app.operator', true) = 'true'
            )
            """
        )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON tag_embeddings TO secondbrain_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS tag_embeddings")
