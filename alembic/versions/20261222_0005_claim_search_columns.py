"""claim embedding and tsvector

Revision ID: 0005_claim_search
Revises: 0004_entities
Create Date: 2026-12-22

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0005_claim_search"
down_revision: Union[str, Sequence[str], None] = "0004_entities"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE claims ADD COLUMN embedding vector(1536)")
    op.execute(
        """
        ALTER TABLE claims
        ADD COLUMN tsv tsvector
        GENERATED ALWAYS AS (to_tsvector('english', claim_text)) STORED
        """
    )
    op.execute("CREATE INDEX ix_claims_tsv ON claims USING GIN (tsv)")
    op.execute(
        "CREATE INDEX ix_claims_embedding ON claims USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_claims_embedding")
    op.execute("DROP INDEX IF EXISTS ix_claims_tsv")
    op.execute("ALTER TABLE claims DROP COLUMN IF EXISTS tsv")
    op.execute("ALTER TABLE claims DROP COLUMN IF EXISTS embedding")
