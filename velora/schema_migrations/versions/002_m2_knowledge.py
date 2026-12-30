"""Add separated PostgreSQL knowledge indexes using pgvector and full-text search."""

from alembic import op
from sqlalchemy import text

revision = "002_m2_knowledge"
down_revision = "001_m2_financial"


def upgrade():
    connection = op.get_bind()
    ready = connection.scalar(text(
        "SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector') AND to_regtype('vector') IS NOT NULL"
    ))
    if not ready:
        raise RuntimeError("Enable pgvector in the dedicated development PostgreSQL database and its search path.")

    op.execute("""
        CREATE TABLE knowledge_models (
            id varchar(32) PRIMARY KEY,
            name text NOT NULL,
            revision varchar(64) NOT NULL,
            dimensions integer NOT NULL CHECK (dimensions > 0),
            configuration jsonb NOT NULL,
            UNIQUE (id, dimensions)
        )
    """)
    op.execute("""
        CREATE TABLE knowledge_case_chunks (
            id varchar(32) PRIMARY KEY,
            case_id varchar(36) NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
            organization_id varchar(48) NOT NULL,
            document_id varchar(36) NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            document_revision integer NOT NULL,
            checksum varchar(64) NOT NULL,
            kind varchar(50) NOT NULL,
            assessment_year varchar(7) NOT NULL,
            financial_year varchar(7),
            page integer NOT NULL,
            heading text NOT NULL,
            content text NOT NULL,
            location jsonb NOT NULL,
            verification_status text NOT NULL,
            processing_status text NOT NULL,
            suspicious boolean NOT NULL,
            model_id varchar(32) NOT NULL,
            dimensions integer NOT NULL,
            embedding vector NOT NULL,
            FOREIGN KEY (model_id, dimensions) REFERENCES knowledge_models(id, dimensions),
            CHECK (vector_dims(embedding) = dimensions)
        )
    """)
    op.execute("CREATE INDEX knowledge_case_filter ON knowledge_case_chunks (case_id, organization_id, model_id)")
    op.execute("CREATE INDEX knowledge_case_fts ON knowledge_case_chunks USING gin (to_tsvector('english', content))")
    op.execute("""
        CREATE TABLE knowledge_official_sources (
            id varchar(32) PRIMARY KEY,
            source_key text NOT NULL,
            url text NOT NULL,
            authority text NOT NULL,
            assessment_year varchar(7) NOT NULL,
            source_kind text NOT NULL,
            version text NOT NULL,
            checksum varchar(64) NOT NULL,
            publication_date date,
            effective_date date,
            reviewed_on date NOT NULL,
            active boolean NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE knowledge_official_chunks (
            id varchar(32) PRIMARY KEY,
            source_id varchar(32) NOT NULL REFERENCES knowledge_official_sources(id) ON DELETE CASCADE,
            chunk_key text NOT NULL,
            heading text NOT NULL,
            page integer,
            content text NOT NULL,
            model_id varchar(32) NOT NULL,
            dimensions integer NOT NULL,
            embedding vector NOT NULL,
            FOREIGN KEY (model_id, dimensions) REFERENCES knowledge_models(id, dimensions),
            CHECK (vector_dims(embedding) = dimensions)
        )
    """)
    op.execute("CREATE INDEX knowledge_official_filter ON knowledge_official_chunks (model_id, source_id)")
    op.execute("CREATE INDEX knowledge_official_fts ON knowledge_official_chunks USING gin (to_tsvector('english', content))")
