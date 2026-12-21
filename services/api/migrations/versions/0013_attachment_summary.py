"""attachment summaries: image captions/summary columns and summary sessions

Revision ID: 0013_attachment_summary
Revises: 0012_phase6_support
Create Date: 2026-12-21
"""

from __future__ import annotations

from alembic import op

revision = "0013_attachment_summary"
down_revision = "0012_phase6_support"
branch_labels = None
depends_on = None

TENANT_TABLES = ("attachment_summary_sessions",)


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE attachments
          ADD COLUMN IF NOT EXISTS summary text,
          ADD COLUMN IF NOT EXISTS summary_status text NOT NULL DEFAULT 'none',
          ADD COLUMN IF NOT EXISTS summary_provider text,
          ADD COLUMN IF NOT EXISTS summary_model text,
          ADD COLUMN IF NOT EXISTS summary_generated_at timestamptz
        """
    )
    op.execute(
        """
        CREATE TABLE attachment_summary_sessions (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          attachment_id uuid NOT NULL,
          provider text NOT NULL,
          model text NOT NULL,
          reasoning_effort text,
          provider_config_id uuid,
          credential_scope text NOT NULL,
          prompt jsonb NOT NULL DEFAULT '[]',
          status text NOT NULL DEFAULT 'pending',
          created_at timestamptz NOT NULL DEFAULT now(),
          expires_at timestamptz NOT NULL,
          consumed_at timestamptz,
          completed_at timestamptz,
          usage_id uuid,
          CONSTRAINT attachment_summary_sessions_tenant_id_id_key UNIQUE (tenant_id, id),
          FOREIGN KEY (tenant_id, attachment_id) REFERENCES attachments (tenant_id, id)
            ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX attachment_summary_sessions_attachment_idx "
        "ON attachment_summary_sessions (tenant_id, attachment_id, created_at DESC)"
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
            GRANT SELECT, INSERT, UPDATE, DELETE
              ON attachment_summary_sessions TO secondbrain_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS attachment_summary_sessions")
    op.execute(
        """
        ALTER TABLE attachments
          DROP COLUMN IF EXISTS summary_generated_at,
          DROP COLUMN IF EXISTS summary_model,
          DROP COLUMN IF EXISTS summary_provider,
          DROP COLUMN IF EXISTS summary_status,
          DROP COLUMN IF EXISTS summary
        """
    )
