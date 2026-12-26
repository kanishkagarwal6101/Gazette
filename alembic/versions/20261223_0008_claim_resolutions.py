"""claim resolutions against ground truth

Revision ID: 0008_resolutions
Revises: 0007_outcomes
Create Date: 2026-12-23

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008_resolutions"
down_revision: Union[str, Sequence[str], None] = "0007_outcomes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "claim_resolutions",
        sa.Column("claim_id", sa.Integer(), sa.ForeignKey("claims.id"), primary_key=True),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("window", sa.Text()),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "outcome IN ('true', 'false', 'pending')",
            name="claim_resolutions_outcome_check",
        ),
    )


def downgrade() -> None:
    op.drop_table("claim_resolutions")
