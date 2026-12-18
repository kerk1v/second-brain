"""Phase 2: versions, spaces, tags, links, pins, attachments, reminders, notifications, outbox.

Revision ID: 0002_phase2
Revises: 0001_initial
Create Date: 2026-12-18
"""

from __future__ import annotations

from alembic import op

revision = "0002_phase2"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

TENANT_TABLES = [
    "spaces",
    "tags",
    "document_tags",
    "document_links",
    "document_versions",
    "pins",
    "attachments",
    "user_workspace_preferences",
    "reminders",
    "notifications",
    "outbox_events",
]


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE documents
          ADD COLUMN space_id uuid,
          ADD COLUMN inbox boolean NOT NULL DEFAULT true,
          ADD COLUMN content_hash text NOT NULL DEFAULT ''
        """
    )
    op.execute("UPDATE documents SET inbox = true WHERE space_id IS NULL")

    op.execute(
        """
        CREATE TABLE spaces (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id),
          name text NOT NULL,
          icon text,
          position integer NOT NULL DEFAULT 0,
          created_at timestamptz NOT NULL DEFAULT now(),
          deleted_at timestamptz,
          UNIQUE (tenant_id, id)
        )
        """
    )
    op.execute(
        """
        ALTER TABLE documents
          ADD CONSTRAINT documents_space_fk
          FOREIGN KEY (tenant_id, space_id) REFERENCES spaces (tenant_id, id)
        """
    )

    op.execute(
        """
        CREATE TABLE tags (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id),
          name text NOT NULL,
          color text,
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (tenant_id, id)
        )
        """
    )
    op.execute("CREATE UNIQUE INDEX tags_tenant_lower_name_idx ON tags (tenant_id, lower(name))")

    op.execute(
        """
        CREATE TABLE document_tags (
          tenant_id uuid NOT NULL,
          document_id uuid NOT NULL,
          tag_id uuid NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (tenant_id, document_id, tag_id),
          FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id)
            ON DELETE CASCADE,
          FOREIGN KEY (tenant_id, tag_id) REFERENCES tags (tenant_id, id)
            ON DELETE CASCADE
        )
        """
    )
    op.execute("CREATE INDEX document_tags_tag_idx ON document_tags (tenant_id, tag_id)")

    op.execute(
        """
        CREATE TABLE document_links (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id),
          source_document_id uuid NOT NULL,
          target_document_id uuid,
          target_title text NOT NULL,
          link_type text NOT NULL DEFAULT 'wiki',
          created_at timestamptz NOT NULL DEFAULT now(),
          FOREIGN KEY (tenant_id, source_document_id)
            REFERENCES documents (tenant_id, id) ON DELETE CASCADE,
          FOREIGN KEY (tenant_id, target_document_id)
            REFERENCES documents (tenant_id, id)
        )
        """
    )
    op.execute(
        "CREATE INDEX document_links_source_idx ON document_links (tenant_id, source_document_id)"
    )
    op.execute(
        "CREATE INDEX document_links_target_idx ON document_links (tenant_id, target_document_id)"
    )

    op.execute(
        """
        CREATE TABLE document_versions (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id),
          document_id uuid NOT NULL,
          version integer NOT NULL,
          title text NOT NULL DEFAULT '',
          content jsonb NOT NULL,
          plaintext text NOT NULL DEFAULT '',
          content_hash text NOT NULL,
          created_by uuid NOT NULL,
          source text NOT NULL DEFAULT 'autosave',
          created_at timestamptz NOT NULL DEFAULT now(),
          UNIQUE (tenant_id, document_id, version),
          FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id)
            ON DELETE CASCADE,
          FOREIGN KEY (tenant_id, created_by) REFERENCES memberships (tenant_id, user_id)
        )
        """
    )

    op.execute(
        """
        CREATE TABLE pins (
          tenant_id uuid NOT NULL,
          user_id uuid NOT NULL,
          document_id uuid NOT NULL,
          position integer NOT NULL DEFAULT 0,
          created_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (tenant_id, user_id, document_id),
          FOREIGN KEY (tenant_id, user_id) REFERENCES memberships (tenant_id, user_id)
            ON DELETE CASCADE,
          FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id)
            ON DELETE CASCADE
        )
        """
    )

    op.execute(
        """
        CREATE TABLE attachments (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id),
          document_id uuid,
          s3_key text NOT NULL,
          preview_key text,
          filename text NOT NULL,
          content_type text NOT NULL,
          size_bytes bigint NOT NULL CHECK (size_bytes >= 0),
          sha256 text,
          status text NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending', 'uploaded', 'scanning', 'ready', 'failed',
                              'quarantined', 'deleted')),
          created_by uuid NOT NULL,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          deleted_at timestamptz,
          UNIQUE (tenant_id, id),
          FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id),
          FOREIGN KEY (tenant_id, created_by) REFERENCES memberships (tenant_id, user_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX attachments_tenant_document_idx "
        "ON attachments (tenant_id, document_id) WHERE deleted_at IS NULL"
    )

    op.execute(
        """
        CREATE TABLE user_workspace_preferences (
          tenant_id uuid NOT NULL,
          user_id uuid NOT NULL,
          settings jsonb NOT NULL DEFAULT '{}'::jsonb,
          updated_at timestamptz NOT NULL DEFAULT now(),
          PRIMARY KEY (tenant_id, user_id),
          FOREIGN KEY (tenant_id, user_id) REFERENCES memberships (tenant_id, user_id)
            ON DELETE CASCADE
        )
        """
    )

    op.execute(
        """
        CREATE TABLE reminders (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id),
          user_id uuid NOT NULL,
          document_id uuid,
          message text NOT NULL DEFAULT '',
          remind_at timestamptz NOT NULL,
          timezone text NOT NULL DEFAULT 'UTC',
          status text NOT NULL DEFAULT 'scheduled'
            CHECK (status IN ('scheduled', 'delivered', 'cancelled')),
          workflow_id text,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          delivered_at timestamptz,
          UNIQUE (tenant_id, id),
          FOREIGN KEY (tenant_id, user_id) REFERENCES memberships (tenant_id, user_id)
            ON DELETE CASCADE,
          FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id)
        )
        """
    )
    op.execute("CREATE INDEX reminders_due_idx ON reminders (status, remind_at)")

    op.execute(
        """
        CREATE TABLE notifications (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id),
          user_id uuid NOT NULL,
          reminder_id uuid,
          title text NOT NULL,
          body text NOT NULL DEFAULT '',
          created_at timestamptz NOT NULL DEFAULT now(),
          read_at timestamptz,
          FOREIGN KEY (tenant_id, user_id) REFERENCES memberships (tenant_id, user_id)
            ON DELETE CASCADE,
          FOREIGN KEY (tenant_id, reminder_id) REFERENCES reminders (tenant_id, id)
            ON DELETE SET NULL (reminder_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX notifications_user_idx ON notifications (tenant_id, user_id, created_at DESC)"
    )

    op.execute(
        """
        CREATE TABLE outbox_events (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id),
          event_type text NOT NULL,
          aggregate_type text NOT NULL,
          aggregate_id uuid NOT NULL,
          payload jsonb NOT NULL DEFAULT '{}'::jsonb,
          created_at timestamptz NOT NULL DEFAULT now(),
          published_at timestamptz,
          attempts integer NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        "CREATE INDEX outbox_unpublished_idx ON outbox_events (created_at) "
        "WHERE published_at IS NULL"
    )

    for table in TENANT_TABLES:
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
        CREATE OR REPLACE FUNCTION fetch_unpublished_outbox(batch_size integer DEFAULT 20)
        RETURNS TABLE (
          id uuid,
          tenant_id uuid,
          event_type text,
          aggregate_type text,
          aggregate_id uuid,
          payload jsonb
        )
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
          SELECT o.id, o.tenant_id, o.event_type, o.aggregate_type,
                 o.aggregate_id, o.payload
          FROM outbox_events o
          WHERE o.published_at IS NULL
          ORDER BY o.created_at
          LIMIT batch_size
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION fetch_unpublished_outbox(integer) FROM PUBLIC")

    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE
              ON spaces, tags, document_tags, document_links, document_versions,
                 pins, attachments, user_workspace_preferences, reminders,
                 notifications, outbox_events
              TO secondbrain_app;
            GRANT EXECUTE ON FUNCTION fetch_unpublished_outbox(integer)
              TO secondbrain_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS fetch_unpublished_outbox(integer)")
    op.execute("ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_space_fk")
    op.execute("ALTER TABLE documents DROP COLUMN IF EXISTS content_hash")
    op.execute("ALTER TABLE documents DROP COLUMN IF EXISTS inbox")
    op.execute("ALTER TABLE documents DROP COLUMN IF EXISTS space_id")
    for table in reversed(TENANT_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {table}")
