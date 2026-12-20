"""phase 4 local models: 384-dim local embeddings, local reranker defaults

Revision ID: 0005_phase4_local_models
Revises: 0004_phase4
Create Date: 2026-12-20
"""

from __future__ import annotations

from alembic import op

revision = "0005_phase4_local_models"
down_revision = "0004_phase4"
branch_labels = None
depends_on = None

LOCAL_GENERATION = "gen-0005-local"
LOCAL_EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
LOCAL_RERANK_MODEL = "ms-marco-MiniLM-L-6-v2"


def upgrade() -> None:
    # Chunk embeddings are derived data and change dimension from 1536 to the
    # local multilingual-e5-small model's 384. Rebuild the table; enabled
    # workspaces are scheduled for a backfill below.
    op.execute("DROP TABLE IF EXISTS document_chunks")
    op.execute(
        """
        CREATE TABLE document_chunks (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          document_id uuid NOT NULL,
          generation text NOT NULL DEFAULT 'gen-default',
          chunk_index integer NOT NULL,
          text text NOT NULL,
          token_count integer NOT NULL,
          content_hash text NOT NULL,
          embedding vector(384),
          embedding_provider text,
          embedding_model text,
          embedding_dimensions integer,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id)
            ON DELETE CASCADE,
          CONSTRAINT document_chunks_unique_chunk
            UNIQUE (tenant_id, document_id, generation, chunk_index)
        )
        """
    )
    op.execute(
        "CREATE INDEX document_chunks_lookup_idx "
        "ON document_chunks (tenant_id, generation, embedding_model)"
    )
    op.execute(
        "CREATE INDEX document_chunks_embedding_idx "
        "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute("ALTER TABLE document_chunks ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE document_chunks FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY document_chunks_tenant_isolation ON document_chunks
        USING (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON document_chunks TO secondbrain_app;
          END IF;
        END $$;
        """
    )

    op.execute(
        "ALTER TABLE ai_workspace_settings "
        "ALTER COLUMN embedding_dimensions SET DEFAULT 384"
    )
    op.execute(
        f"""
        UPDATE ai_workspace_settings
        SET embedding_provider = 'local',
            embedding_model = '{LOCAL_EMBEDDING_MODEL}',
            embedding_dimensions = 384,
            embedding_generation = '{LOCAL_GENERATION}',
            reembed_status = NULL,
            reembed_target_provider = NULL,
            reembed_target_model = NULL,
            reembed_target_generation = NULL,
            reembed_started_at = NULL,
            rerank_provider = 'local',
            rerank_model = '{LOCAL_RERANK_MODEL}',
            updated_at = now()
        """
    )
    op.execute(
        f"""
        INSERT INTO outbox_events
          (id, tenant_id, event_type, aggregate_type, aggregate_id, payload)
        SELECT gen_random_uuid(), tenant_id, 'semantic.backfill', 'workspace', tenant_id,
               jsonb_build_object(
                 'generation', '{LOCAL_GENERATION}',
                 'provider', 'local',
                 'model', '{LOCAL_EMBEDDING_MODEL}'
               )
        FROM ai_workspace_settings
        WHERE semantic_enabled = true
        """
    )
    op.execute(
        "UPDATE ai_provider_configs "
        "SET deleted_at = now(), status = 'deleted', "
        "encrypted_credentials = ''::bytea, credential_hint = '', updated_at = now() "
        "WHERE provider IN ('cohere', 'voyage') AND deleted_at IS NULL"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS document_chunks")
    op.execute(
        """
        CREATE TABLE document_chunks (
          id uuid PRIMARY KEY,
          tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
          document_id uuid NOT NULL,
          generation text NOT NULL DEFAULT 'gen-default',
          chunk_index integer NOT NULL,
          text text NOT NULL,
          token_count integer NOT NULL,
          content_hash text NOT NULL,
          embedding vector(1536),
          embedding_provider text,
          embedding_model text,
          embedding_dimensions integer,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now(),
          FOREIGN KEY (tenant_id, document_id) REFERENCES documents (tenant_id, id)
            ON DELETE CASCADE,
          CONSTRAINT document_chunks_unique_chunk
            UNIQUE (tenant_id, document_id, generation, chunk_index)
        )
        """
    )
    op.execute(
        "CREATE INDEX document_chunks_lookup_idx "
        "ON document_chunks (tenant_id, generation, embedding_model)"
    )
    op.execute(
        "CREATE INDEX document_chunks_embedding_idx "
        "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute("ALTER TABLE document_chunks ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE document_chunks FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY document_chunks_tenant_isolation ON document_chunks
        USING (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'secondbrain_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON document_chunks TO secondbrain_app;
          END IF;
        END $$;
        """
    )
    op.execute(
        "ALTER TABLE ai_workspace_settings "
        "ALTER COLUMN embedding_dimensions SET DEFAULT 1536"
    )
