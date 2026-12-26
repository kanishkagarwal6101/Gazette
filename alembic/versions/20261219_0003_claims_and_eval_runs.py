"""claims and eval_runs

Revision ID: 0003_claims_eval
Revises: 0002_sources_articles
Create Date: 2026-12-19

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_claims_eval"
down_revision: Union[str, Sequence[str], None] = "0002_sources_articles"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "claims",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("article_id", sa.Integer(), sa.ForeignKey("articles.id"), nullable=False),
        sa.Column("player_name", sa.Text(), nullable=False),
        sa.Column("from_club_name", sa.Text()),
        sa.Column("to_club_name", sa.Text(), nullable=False),
        sa.Column("fee_text", sa.Text()),
        sa.Column("fee_eur", sa.Numeric(12, 2)),
        sa.Column("stage", sa.Text(), nullable=False),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column("journalist_name", sa.Text()),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("extraction_model", sa.Text(), nullable=False),
        sa.Column("extraction_version", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "stage IN ('interest', 'talks', 'bid', 'agreed', 'done')",
            name="claims_stage_check",
        ),
        sa.UniqueConstraint(
            "article_id",
            "extraction_version",
            "player_name",
            "to_club_name",
            name="uq_claims_article_version_player_club",
        ),
    )
    op.create_index("ix_claims_published_at", "claims", ["published_at"])
    op.create_table(
        "eval_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("eval_name", sa.Text(), nullable=False),
        sa.Column("config_json", postgresql.JSONB(), nullable=False),
        sa.Column("metrics_json", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("eval_runs")
    op.drop_index("ix_claims_published_at", table_name="claims")
    op.drop_table("claims")
