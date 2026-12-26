"""article chunks for the classic RAG path

Revision ID: 0006_article_chunks
Revises: 0005_claim_search
Create Date: 2026-12-22

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0006_article_chunks"
down_revision: Union[str, Sequence[str], None] = "0005_claim_search"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE article_chunks (
            id SERIAL PRIMARY KEY,
            article_id INTEGER NOT NULL REFERENCES articles(id),
            chunk_index INTEGER NOT NULL,
            text TEXT NOT NULL,
            token_count INTEGER NOT NULL,
            embedding vector(1536),
            tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
            published_at TIMESTAMPTZ NOT NULL,
            CONSTRAINT uq_article_chunks_article_index UNIQUE (article_id, chunk_index)
        )
        """
    )
    op.execute("CREATE INDEX ix_article_chunks_published_at ON article_chunks (published_at)")
    op.execute("CREATE INDEX ix_article_chunks_tsv ON article_chunks USING GIN (tsv)")
    op.execute(
        "CREATE INDEX ix_article_chunks_embedding ON article_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_article_chunks_embedding")
    op.execute("DROP INDEX IF EXISTS ix_article_chunks_tsv")
    op.execute("DROP INDEX IF EXISTS ix_article_chunks_published_at")
    op.execute("DROP TABLE IF EXISTS article_chunks")
