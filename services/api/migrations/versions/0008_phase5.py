"""phase 5: AI assistant threads, messages, pending actions and stream sessions

Revision ID: 0008_phase5
Revises: 0007_phase4_editor_v2
Create Date: 2026-12-20
"""

from __future__ import annotations

from alembic import op

revision = "0008_phase5"
down_revision = "0007_phase4_editor_v2"
branch_labels = None
depends_on = None

NEW_TABLES = (
    "ai_threads",
    "ai_messages",
    "ai_pending_actions",
    "ai_stream_sessions",
)


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE ai_workspace_settings
          ADD COLUMN IF NOT EXISTS assistant_enabled boolean NOT NULL DEFAULT false,
          ADD COLUMN IF NOT EXISTS default_provider text,
          ADD COLUMN IF NOT EXISTS default_model text,
          ADD COLUMN IF NOT EXISTS default_reasoning_effort text
        """
    )
    op.execute(
        """
        ALTER TABLE ai_user_settings
          ADD COLUMN IF NOT EXISTS default_provider text,
          ADD COLUMN IF NOT EXISTS default_model text,
          ADD COLUMN IF NOT EXISTS default_reasoning_effort text,
          ADD COLUMN IF NOT EXISTS assistant_opt_out boolean NOT NULL DEFAULT false
        """
    )

    op.execute(
        """
        CREATE TABLE ai_threads (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          title text NOT NULL DEFAULT '',
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          deleted_at timestamptz,
          UNIQUE (tenant_id, id)
        )
        """
    )
    op.execute(
        "CREATE INDEX ai_threads_tenant_user_idx "
        "ON ai_threads (tenant_id, user_id, updated_at DESC)"
    )

    op.execute(
        """
        CREATE TABLE ai_messages (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          thread_id uuid NOT NULL,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          role text NOT NULL CHECK (role IN ('user', 'assistant')),
          mode text NOT NULL,
          content text NOT NULL DEFAULT '',
          citations jsonb NOT NULL DEFAULT '[]'::jsonb,
          provider text,
          model text,
          reasoning_effort text,
          usage_id uuid,
          created_at timestamptz NOT NULL DEFAULT now(),
          FOREIGN KEY (tenant_id, thread_id) REFERENCES ai_threads (tenant_id, id)
            ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ai_messages_tenant_thread_idx "
        "ON ai_messages (tenant_id, thread_id, created_at)"
    )

    op.execute(
        """
        CREATE TABLE ai_pending_actions (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          thread_id uuid NOT NULL,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          action_type text NOT NULL CHECK (
            action_type IN ('create_note', 'update_note', 'apply_suggestions')
          ),
          target_document_id uuid,
          payload jsonb NOT NULL DEFAULT '{}'::jsonb,
          preview jsonb NOT NULL DEFAULT '{}'::jsonb,
          status text NOT NULL DEFAULT 'pending' CHECK (
            status IN ('pending', 'applied', 'cancelled', 'failed')
          ),
          result_document_id uuid,
          error text,
          created_at timestamptz NOT NULL DEFAULT now(),
          resolved_at timestamptz,
          FOREIGN KEY (tenant_id, thread_id) REFERENCES ai_threads (tenant_id, id)
            ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ai_pending_actions_tenant_thread_idx "
        "ON ai_pending_actions (tenant_id, thread_id, created_at)"
    )

    op.execute(
        """
        CREATE TABLE ai_stream_sessions (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          thread_id uuid NOT NULL,
          user_message_id uuid NOT NULL,
          provider text NOT NULL,
          model text NOT NULL,
          reasoning_effort text,
          provider_config_id uuid,
          credential_scope text NOT NULL,
          mode text NOT NULL,
          citations jsonb NOT NULL DEFAULT '[]'::jsonb,
          prompt jsonb NOT NULL DEFAULT '[]'::jsonb,
          target_document_id uuid,
          status text NOT NULL DEFAULT 'pending',
          created_at timestamptz NOT NULL DEFAULT now(),
          expires_at timestamptz NOT NULL,
          consumed_at timestamptz,
          completed_at timestamptz,
          assistant_message_id uuid,
          FOREIGN KEY (tenant_id, thread_id) REFERENCES ai_threads (tenant_id, id)
            ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ai_stream_sessions_tenant_user_created_idx "
        "ON ai_stream_sessions (tenant_id, user_id, created_at)"
    )

    for table in NEW_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (
              tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
            )
            WITH CHECK (
              tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
            )
            """
        )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE
              ON ai_threads, ai_messages, ai_pending_actions, ai_stream_sessions
              TO secondbrain_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    for table in reversed(NEW_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")
    op.execute(
        """
        ALTER TABLE ai_user_settings
          DROP COLUMN IF EXISTS assistant_opt_out,
          DROP COLUMN IF EXISTS default_reasoning_effort,
          DROP COLUMN IF EXISTS default_model,
          DROP COLUMN IF EXISTS default_provider
        """
    )
    op.execute(
        """
        ALTER TABLE ai_workspace_settings
          DROP COLUMN IF EXISTS default_reasoning_effort,
          DROP COLUMN IF EXISTS default_model,
          DROP COLUMN IF EXISTS default_provider,
          DROP COLUMN IF EXISTS assistant_enabled
        """
    )
