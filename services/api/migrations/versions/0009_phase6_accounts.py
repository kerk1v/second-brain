"""phase 6 accounts: local auth columns, email tokens, invitations, audit events

Revision ID: 0009_phase6_accounts
Revises: 0008_phase5
Create Date: 2026-12-21
"""

from __future__ import annotations

from alembic import op

revision = "0009_phase6_accounts"
down_revision = "0008_phase5"
branch_labels = None
depends_on = None

NEW_TENANT_TABLES = ("workspace_invitations", "audit_events")
OPERATOR_TABLES = (
    "memberships",
    "documents",
    "attachments",
    "workspace_invitations",
)


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE users
          ADD COLUMN IF NOT EXISTS password_hash text,
          ADD COLUMN IF NOT EXISTS email_verified_at timestamptz,
          ADD COLUMN IF NOT EXISTS is_operator boolean NOT NULL DEFAULT false,
          ADD COLUMN IF NOT EXISTS failed_login_attempts integer NOT NULL DEFAULT 0,
          ADD COLUMN IF NOT EXISTS locked_until timestamptz
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS users_email_lower_idx ON users (lower(email))")

    op.execute(
        """
        CREATE TABLE email_tokens (
          id uuid PRIMARY KEY,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          purpose text NOT NULL CHECK (purpose IN ('verify_email', 'reset_password')),
          token_hash text NOT NULL UNIQUE,
          expires_at timestamptz NOT NULL,
          used_at timestamptz,
          created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX email_tokens_user_idx ON email_tokens (user_id, purpose, created_at DESC)"
    )

    op.execute(
        """
        CREATE TABLE workspace_invitations (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          email text NOT NULL,
          role text NOT NULL CHECK (role IN ('admin', 'member', 'viewer')),
          token_hash text NOT NULL UNIQUE,
          invited_by uuid NOT NULL REFERENCES users(id),
          status text NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending', 'accepted', 'revoked', 'expired')),
          expires_at timestamptz NOT NULL,
          accepted_at timestamptz,
          accepted_by uuid REFERENCES users(id),
          created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX workspace_invitations_tenant_idx "
        "ON workspace_invitations (tenant_id, status, created_at DESC)"
    )

    op.execute(
        """
        CREATE TABLE audit_events (
          id uuid PRIMARY KEY,
          tenant_id uuid REFERENCES tenants(id) ON DELETE SET NULL,
          actor_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
          action text NOT NULL,
          target_type text NOT NULL,
          target_id text,
          metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
          ip_hash text,
          created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX audit_events_tenant_created_idx "
        "ON audit_events (tenant_id, created_at DESC)"
    )
    op.execute("CREATE INDEX audit_events_created_idx ON audit_events (created_at DESC)")

    for table in NEW_TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")

    op.execute(
        """
        CREATE POLICY workspace_invitations_tenant_isolation ON workspace_invitations
        USING (
          tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
          OR current_setting('app.operator', true) = 'true'
          OR token_hash = nullif(current_setting('app.invitation_token_hash', true), '')
        )
        WITH CHECK (
          tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
          OR current_setting('app.operator', true) = 'true'
        )
        """
    )
    op.execute(
        """
        CREATE POLICY audit_events_tenant_isolation ON audit_events
        USING (
          tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
          OR current_setting('app.operator', true) = 'true'
        )
        WITH CHECK (
          tenant_id IS NULL
          OR tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid
          OR current_setting('app.operator', true) = 'true'
        )
        """
    )
    for table in OPERATOR_TABLES:
        op.execute(
            f"""
            CREATE POLICY {table}_operator_all ON {table}
            FOR ALL
            USING (current_setting('app.operator', true) = 'true')
            WITH CHECK (current_setting('app.operator', true) = 'true')
            """
        )

    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE
              ON email_tokens, workspace_invitations, audit_events
              TO secondbrain_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    for table in OPERATOR_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {table}_operator_all ON {table}")
    op.execute("DROP TABLE IF EXISTS audit_events")
    op.execute("DROP TABLE IF EXISTS workspace_invitations")
    op.execute("DROP TABLE IF EXISTS email_tokens")
    op.execute("DROP INDEX IF EXISTS users_email_lower_idx")
    op.execute(
        """
        ALTER TABLE users
          DROP COLUMN IF EXISTS locked_until,
          DROP COLUMN IF EXISTS failed_login_attempts,
          DROP COLUMN IF EXISTS is_operator,
          DROP COLUMN IF EXISTS email_verified_at,
          DROP COLUMN IF EXISTS password_hash
        """
    )
