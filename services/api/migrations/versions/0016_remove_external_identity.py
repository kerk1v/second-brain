"""remove external identity columns after moving to local accounts

Revision ID: 0016_remove_external_identity
Revises: 0015_para_code
Create Date: 2026-12-22
"""

from __future__ import annotations

from alembic import op

revision = "0016_remove_external_identity"
down_revision = "0015_para_code"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE tenants DROP COLUMN IF EXISTS clerk_org_id")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS clerk_user_id")


def downgrade() -> None:
    op.execute("ALTER TABLE tenants ADD COLUMN IF NOT EXISTS clerk_org_id text UNIQUE")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS clerk_user_id text")
    op.execute("UPDATE users SET clerk_user_id = 'legacy:' || id WHERE clerk_user_id IS NULL")
    op.execute("ALTER TABLE users ALTER COLUMN clerk_user_id SET NOT NULL")
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT users_clerk_user_id_key UNIQUE (clerk_user_id)"
    )
