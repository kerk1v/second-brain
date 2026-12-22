"""plan access policies and per-user plan grants (ADR 0047)

Revision ID: 0017_plan_access
Revises: 0016_remove_external_identity
Create Date: 2026-12-22
"""

from __future__ import annotations

from alembic import op

revision = "0017_plan_access"
down_revision = "0016_remove_external_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE plan_catalog
          ADD COLUMN IF NOT EXISTS access_policy text NOT NULL DEFAULT 'public',
          ADD CONSTRAINT plan_catalog_access_policy_check
            CHECK (access_policy IN ('public', 'admin_only', 'granted'))
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS plan_grants (
          id uuid PRIMARY KEY,
          plan_id text NOT NULL REFERENCES plan_catalog(id) ON DELETE CASCADE,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          granted_by uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          reason text NOT NULL DEFAULT '',
          created_at timestamptz NOT NULL DEFAULT now(),
          revoked_at timestamptz,
          expires_at timestamptz
        )
        """
    )
    op.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS plan_grants_active_unique
          ON plan_grants (plan_id, user_id)
          WHERE revoked_at IS NULL
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS plan_grants_user_idx ON plan_grants (user_id, plan_id)"
    )
    op.execute(
        """
        INSERT INTO plan_catalog
          (id, label, description, max_members, max_documents, storage_bytes,
           monthly_price_usd, yearly_price_usd, trial_days, is_active, position,
           access_policy)
        VALUES
          ('socios-aspathi', 'Socios ASPATHI',
           'Invitation-only plan for designated ASPATHI members.',
           25, 50000, 53687091200, 0, 0, 0, true, 3, 'granted')
        ON CONFLICT (id) DO NOTHING
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON plan_grants TO secondbrain_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM plan_grants")
    op.execute("DROP TABLE IF EXISTS plan_grants")
    op.execute(
        "DELETE FROM plan_catalog WHERE id = 'socios-aspathi' AND access_policy = 'granted'"
    )
    op.execute(
        "ALTER TABLE plan_catalog DROP CONSTRAINT IF EXISTS plan_catalog_access_policy_check"
    )
    op.execute("ALTER TABLE plan_catalog DROP COLUMN IF EXISTS access_policy")
