"""PARA structure and CODE workflow: space kinds, note archive/summary/source, share links

Revision ID: 0015_para_code
Revises: 0014_tag_suggestions
Create Date: 2026-12-22
"""

from __future__ import annotations

from alembic import op

revision = "0015_para_code"
down_revision = "0014_tag_suggestions"
branch_labels = None
depends_on = None

TENANT_TABLES = ("document_share_links",)


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE spaces
          ADD COLUMN IF NOT EXISTS kind text NOT NULL DEFAULT 'resource',
          ADD COLUMN IF NOT EXISTS outcome text,
          ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'active',
          ADD COLUMN IF NOT EXISTS due_date date,
          ADD COLUMN IF NOT EXISTS archived_at timestamptz,
          ADD CONSTRAINT spaces_kind_check
            CHECK (kind IN ('project', 'area', 'resource', 'archive')),
          ADD CONSTRAINT spaces_status_check
            CHECK (status IN ('active', 'paused', 'completed'))
        """
    )
    op.execute(
        """
        ALTER TABLE documents
          ADD COLUMN IF NOT EXISTS archived_at timestamptz,
          ADD COLUMN IF NOT EXISTS summary text,
          ADD COLUMN IF NOT EXISTS source_url text
        """
    )
    op.execute(
        "CREATE INDEX document_archived_idx ON documents (tenant_id, archived_at)"
    )
    op.execute(
        "CREATE INDEX spaces_kind_idx ON spaces (tenant_id, kind, status)"
    )
    op.execute(
        """
        CREATE TABLE document_share_links (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          document_id uuid NOT NULL,
          token_hash text NOT NULL UNIQUE,
          created_by uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          created_at timestamptz NOT NULL DEFAULT now(),
          expires_at timestamptz,
          revoked_at timestamptz,
          CONSTRAINT document_share_links_tenant_id_id_key UNIQUE (tenant_id, id),
          FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id)
            ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX document_share_links_document_idx "
        "ON document_share_links (tenant_id, document_id, created_at DESC)"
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
            GRANT SELECT, INSERT, UPDATE, DELETE ON document_share_links TO secondbrain_app;
          END IF;
        END $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fetch_shared_document(p_token_hash text)
        RETURNS jsonb
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public
        AS $$
        DECLARE
          link record;
          doc record;
        BEGIN
          SELECT tenant_id, document_id
            INTO link
            FROM document_share_links
           WHERE token_hash = p_token_hash
             AND revoked_at IS NULL
             AND (expires_at IS NULL OR expires_at > now());
          IF NOT FOUND THEN
            RETURN NULL;
          END IF;
          PERFORM set_config('app.tenant_id', link.tenant_id::text, true);
          SELECT id, title, content, plaintext, summary, source_url, updated_at
            INTO doc
            FROM documents
           WHERE id = link.document_id
             AND tenant_id = link.tenant_id
             AND deleted_at IS NULL;
          IF NOT FOUND THEN
            RETURN NULL;
          END IF;
          RETURN jsonb_build_object(
            'id', doc.id,
            'title', doc.title,
            'content', doc.content,
            'plaintext', doc.plaintext,
            'summary', doc.summary,
            'source_url', doc.source_url,
            'updated_at', doc.updated_at
          );
        END;
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION fetch_shared_document(text) FROM PUBLIC")
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT EXECUTE ON FUNCTION fetch_shared_document(text) TO secondbrain_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS fetch_shared_document(text)")
    op.execute("DROP TABLE IF EXISTS document_share_links")
    op.execute("ALTER TABLE documents DROP COLUMN IF EXISTS source_url")
    op.execute("ALTER TABLE documents DROP COLUMN IF EXISTS summary")
    op.execute("ALTER TABLE documents DROP COLUMN IF EXISTS archived_at")
    op.execute("ALTER TABLE spaces DROP CONSTRAINT IF EXISTS spaces_status_check")
    op.execute("ALTER TABLE spaces DROP CONSTRAINT IF EXISTS spaces_kind_check")
    op.execute("ALTER TABLE spaces DROP COLUMN IF EXISTS archived_at")
    op.execute("ALTER TABLE spaces DROP COLUMN IF EXISTS due_date")
    op.execute("ALTER TABLE spaces DROP COLUMN IF EXISTS status")
    op.execute("ALTER TABLE spaces DROP COLUMN IF EXISTS outcome")
    op.execute("ALTER TABLE spaces DROP COLUMN IF EXISTS kind")
