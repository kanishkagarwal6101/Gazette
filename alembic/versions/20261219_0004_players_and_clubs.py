"""players, clubs, aliases, and claim entity ids

Revision ID: 0004_entities
Revises: 0003_claims_eval
Create Date: 2026-12-19

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_entities"
down_revision: Union[str, Sequence[str], None] = "0003_claims_eval"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "players",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("wikidata_id", sa.Text()),
        sa.Column("canonical_name", sa.Text(), nullable=False),
        sa.UniqueConstraint("wikidata_id", name="uq_players_wikidata_id"),
    )
    op.create_table(
        "player_aliases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("player_id", sa.Integer(), sa.ForeignKey("players.id"), nullable=False),
        sa.Column("alias", sa.Text(), nullable=False),
        sa.UniqueConstraint("player_id", "alias", name="uq_player_aliases_player_alias"),
    )
    op.create_table(
        "clubs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("wikidata_id", sa.Text()),
        sa.Column("canonical_name", sa.Text(), nullable=False),
        sa.UniqueConstraint("wikidata_id", name="uq_clubs_wikidata_id"),
    )
    op.create_table(
        "club_aliases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("club_id", sa.Integer(), sa.ForeignKey("clubs.id"), nullable=False),
        sa.Column("alias", sa.Text(), nullable=False),
        sa.UniqueConstraint("club_id", "alias", name="uq_club_aliases_club_alias"),
    )
    op.add_column("claims", sa.Column("player_id", sa.Integer(), sa.ForeignKey("players.id")))
    op.add_column("claims", sa.Column("from_club_id", sa.Integer(), sa.ForeignKey("clubs.id")))
    op.add_column("claims", sa.Column("to_club_id", sa.Integer(), sa.ForeignKey("clubs.id")))
    op.create_index("ix_claims_player_id", "claims", ["player_id"])
    op.create_index("ix_claims_to_club_id", "claims", ["to_club_id"])


def downgrade() -> None:
    op.drop_index("ix_claims_to_club_id", table_name="claims")
    op.drop_index("ix_claims_player_id", table_name="claims")
    op.drop_column("claims", "to_club_id")
    op.drop_column("claims", "from_club_id")
    op.drop_column("claims", "player_id")
    op.drop_table("club_aliases")
    op.drop_table("clubs")
    op.drop_table("player_aliases")
    op.drop_table("players")
