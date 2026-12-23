"""track password changes to invalidate older sessions

Revision ID: 0022_user_password_changed
Revises: 0021_user_email_unique
Create Date: 2026-12-23
"""

from __future__ import annotations

from alembic import op

revision = "0022_user_password_changed"
down_revision = "0021_user_email_unique"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE users
          ADD COLUMN IF NOT EXISTS password_changed_at timestamptz
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS password_changed_at")
