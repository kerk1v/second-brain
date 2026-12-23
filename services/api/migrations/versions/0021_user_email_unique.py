"""enforce one account per email address (case-insensitive)

Revision ID: 0021_user_email_unique
Revises: 0020_break_glass_user_target
Create Date: 2026-12-23
"""

from __future__ import annotations

from alembic import op

revision = "0021_user_email_unique"
down_revision = "0020_break_glass_user_target"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        DECLARE duplicates text;
        BEGIN
          SELECT string_agg(lower(email), ', ')
            INTO duplicates
            FROM (
              SELECT lower(email) AS email
              FROM users
              GROUP BY lower(email)
              HAVING count(*) > 1
            ) dup;
          IF duplicates IS NOT NULL THEN
            RAISE EXCEPTION
              'Duplicate user emails must be removed before adding the unique index: %',
              duplicates;
          END IF;
        END $$;
        """
    )
    op.execute("DROP INDEX IF EXISTS users_email_lower_idx")
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS users_email_lower_unique_idx "
        "ON users (lower(email))"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS users_email_lower_unique_idx")
    op.execute("CREATE INDEX IF NOT EXISTS users_email_lower_idx ON users (lower(email))")
