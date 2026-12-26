"""source and journalist Beta reliability

Revision ID: 0009_reliability
Revises: 0008_resolutions
Create Date: 2026-12-23

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009_reliability"
down_revision: Union[str, Sequence[str], None] = "0008_resolutions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "source_reliability",
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("alpha", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("beta", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("entity_type", "entity_id", name="pk_source_reliability"),
        sa.CheckConstraint(
            "entity_type IN ('source', 'journalist')",
            name="source_reliability_entity_type_check",
        ),
        sa.CheckConstraint("alpha > 0", name="source_reliability_alpha_check"),
        sa.CheckConstraint("beta > 0", name="source_reliability_beta_check"),
    )


def downgrade() -> None:
    op.drop_table("source_reliability")
