"""store chunk size so 256, 512, and 1024 can coexist

Revision ID: 0010_chunk_size
Revises: 0009_reliability
Create Date: 2026-12-23

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0010_chunk_size"
down_revision: Union[str, Sequence[str], None] = "0009_reliability"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE article_chunks ADD COLUMN size INTEGER NOT NULL DEFAULT 512")
    op.execute("ALTER TABLE article_chunks DROP CONSTRAINT uq_article_chunks_article_index")
    op.execute(
        "ALTER TABLE article_chunks "
        "ADD CONSTRAINT uq_article_chunks_article_size_index "
        "UNIQUE (article_id, size, chunk_index)"
    )
    op.execute("CREATE INDEX ix_article_chunks_size ON article_chunks (size)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_article_chunks_size")
    op.execute("ALTER TABLE article_chunks DROP CONSTRAINT uq_article_chunks_article_size_index")
    op.execute("DELETE FROM article_chunks WHERE size <> 512")
    op.execute(
        "ALTER TABLE article_chunks "
        "ADD CONSTRAINT uq_article_chunks_article_index UNIQUE (article_id, chunk_index)"
    )
    op.execute("ALTER TABLE article_chunks DROP COLUMN size")
