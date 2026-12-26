"""transfer windows and completed outcomes

Revision ID: 0007_outcomes
Revises: 0006_article_chunks
Create Date: 2026-12-22

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007_outcomes"
down_revision: Union[str, Sequence[str], None] = "0006_article_chunks"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "transfer_windows",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.UniqueConstraint("name", name="uq_transfer_windows_name"),
    )
    op.create_table(
        "transfer_outcomes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("player_id", sa.Integer(), sa.ForeignKey("players.id")),
        sa.Column("from_club_id", sa.Integer(), sa.ForeignKey("clubs.id")),
        sa.Column("to_club_id", sa.Integer(), sa.ForeignKey("clubs.id")),
        sa.Column("player_name", sa.Text(), nullable=False),
        sa.Column("from_club_name", sa.Text()),
        sa.Column("to_club_name", sa.Text(), nullable=False),
        sa.Column("window", sa.Text(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fee_text", sa.Text()),
        sa.Column("fee_eur", sa.Numeric(12, 2)),
        sa.Column("is_loan", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "window",
            "player_name",
            "to_club_name",
            "completed_at",
            "is_loan",
            name="uq_transfer_outcomes_window_player_club_date_loan",
        ),
    )
    op.create_index("ix_transfer_outcomes_player_id", "transfer_outcomes", ["player_id"])
    op.create_index("ix_transfer_outcomes_to_club_id", "transfer_outcomes", ["to_club_id"])
    op.create_index("ix_transfer_outcomes_window", "transfer_outcomes", ["window"])


def downgrade() -> None:
    op.drop_index("ix_transfer_outcomes_window", table_name="transfer_outcomes")
    op.drop_index("ix_transfer_outcomes_to_club_id", table_name="transfer_outcomes")
    op.drop_index("ix_transfer_outcomes_player_id", table_name="transfer_outcomes")
    op.drop_table("transfer_outcomes")
    op.drop_table("transfer_windows")
