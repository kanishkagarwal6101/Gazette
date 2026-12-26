from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    Numeric,
    Text,
    UniqueConstraint,
    Computed,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.index.vector import Vector


class Source(Base):
    """An outlet we collect from. `type` is `api` or `rss`."""

    __tablename__ = "sources"
    __table_args__ = (
        CheckConstraint("type IN ('api', 'rss')", name="sources_type_check"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    domain: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Journalist(Base):
    """A writer at one source. Aliases are other strings we have seen for them."""

    __tablename__ = "journalists"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"), nullable=False)
    aliases: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )


class Article(Base):
    """One collected story. `url` and `content_hash` make collection idempotent."""

    __tablename__ = "articles"
    __table_args__ = (Index("ix_articles_published_at", "published_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"), nullable=False)
    journalist_id: Mapped[int | None] = mapped_column(ForeignKey("journalists.id"))
    url: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    content_hash: Mapped[str] = mapped_column(Text, nullable=False)
    minhash_sig: Mapped[bytes | None] = mapped_column(LargeBinary)
    duplicate_of: Mapped[int | None] = mapped_column(ForeignKey("articles.id"))
    raw_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)


class Player(Base):
    """A footballer. `canonical_name` is the Wikidata English label."""

    __tablename__ = "players"

    id: Mapped[int] = mapped_column(primary_key=True)
    wikidata_id: Mapped[str | None] = mapped_column(Text, unique=True)
    canonical_name: Mapped[str] = mapped_column(Text, nullable=False)


class PlayerAlias(Base):
    """Another string that refers to the same player."""

    __tablename__ = "player_aliases"
    __table_args__ = (
        UniqueConstraint("player_id", "alias", name="uq_player_aliases_player_alias"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False)
    alias: Mapped[str] = mapped_column(Text, nullable=False)


class Club(Base):
    """A football club. `canonical_name` is the Wikidata English label."""

    __tablename__ = "clubs"

    id: Mapped[int] = mapped_column(primary_key=True)
    wikidata_id: Mapped[str | None] = mapped_column(Text, unique=True)
    canonical_name: Mapped[str] = mapped_column(Text, nullable=False)


class ClubAlias(Base):
    """Another string that refers to the same club."""

    __tablename__ = "club_aliases"
    __table_args__ = (
        UniqueConstraint("club_id", "alias", name="uq_club_aliases_club_alias"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    club_id: Mapped[int] = mapped_column(ForeignKey("clubs.id"), nullable=False)
    alias: Mapped[str] = mapped_column(Text, nullable=False)


class Claim(Base):
    """One extracted move. Names stay as written; ids are filled by entity resolution."""

    __tablename__ = "claims"
    __table_args__ = (
        CheckConstraint(
            "stage IN ('interest', 'talks', 'bid', 'agreed', 'done')",
            name="claims_stage_check",
        ),
        UniqueConstraint(
            "article_id",
            "extraction_version",
            "player_name",
            "to_club_name",
            name="uq_claims_article_version_player_club",
        ),
        Index("ix_claims_published_at", "published_at"),
        Index("ix_claims_player_id", "player_id"),
        Index("ix_claims_to_club_id", "to_club_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id"), nullable=False)
    player_id: Mapped[int | None] = mapped_column(ForeignKey("players.id"))
    from_club_id: Mapped[int | None] = mapped_column(ForeignKey("clubs.id"))
    to_club_id: Mapped[int | None] = mapped_column(ForeignKey("clubs.id"))
    player_name: Mapped[str] = mapped_column(Text, nullable=False)
    from_club_name: Mapped[str | None] = mapped_column(Text)
    to_club_name: Mapped[str] = mapped_column(Text, nullable=False)
    fee_text: Mapped[str | None] = mapped_column(Text)
    fee_eur: Mapped[float | None] = mapped_column(Numeric(12, 2))
    stage: Mapped[str] = mapped_column(Text, nullable=False)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    journalist_name: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    extraction_model: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_version: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536))
    tsv: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('english', claim_text)", persisted=True),
    )


class ArticleChunk(Base):
    """One overlapping slice of an original article, for the classic RAG path."""

    __tablename__ = "article_chunks"
    __table_args__ = (
        UniqueConstraint(
            "article_id",
            "size",
            "chunk_index",
            name="uq_article_chunks_article_size_index",
        ),
        Index("ix_article_chunks_published_at", "published_at"),
        Index("ix_article_chunks_size", "size"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id"), nullable=False)
    size: Mapped[int] = mapped_column(nullable=False, default=512)
    chunk_index: Mapped[int] = mapped_column(nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536))
    tsv: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('english', text)", persisted=True),
    )
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TransferWindow(Base):
    """One registration window. Open and close times are stored with the load."""

    __tablename__ = "transfer_windows"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    opens_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)


class TransferOutcome(Base):
    """A completed move. Ground truth for whether a rumour came true."""

    __tablename__ = "transfer_outcomes"
    __table_args__ = (
        UniqueConstraint(
            "window",
            "player_name",
            "to_club_name",
            "completed_at",
            "is_loan",
            name="uq_transfer_outcomes_window_player_club_date_loan",
        ),
        Index("ix_transfer_outcomes_player_id", "player_id"),
        Index("ix_transfer_outcomes_to_club_id", "to_club_id"),
        Index("ix_transfer_outcomes_window", "window"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    player_id: Mapped[int | None] = mapped_column(ForeignKey("players.id"))
    from_club_id: Mapped[int | None] = mapped_column(ForeignKey("clubs.id"))
    to_club_id: Mapped[int | None] = mapped_column(ForeignKey("clubs.id"))
    player_name: Mapped[str] = mapped_column(Text, nullable=False)
    from_club_name: Mapped[str | None] = mapped_column(Text)
    to_club_name: Mapped[str] = mapped_column(Text, nullable=False)
    window: Mapped[str] = mapped_column(Text, nullable=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fee_text: Mapped[str | None] = mapped_column(Text)
    fee_eur: Mapped[float | None] = mapped_column(Numeric(12, 2))
    is_loan: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)


class ClaimResolution(Base):
    """Whether a scored claim came true. Reliability reads this later."""

    __tablename__ = "claim_resolutions"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('true', 'false', 'pending')",
            name="claim_resolutions_outcome_check",
        ),
    )

    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"), primary_key=True)
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    window: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SourceReliability(Base):
    """Beta(α, β) score for one source or journalist."""

    __tablename__ = "source_reliability"
    __table_args__ = (
        CheckConstraint(
            "entity_type IN ('source', 'journalist')",
            name="source_reliability_entity_type_check",
        ),
        CheckConstraint("alpha > 0", name="source_reliability_alpha_check"),
        CheckConstraint("beta > 0", name="source_reliability_beta_check"),
    )

    entity_type: Mapped[str] = mapped_column(Text, primary_key=True)
    entity_id: Mapped[int] = mapped_column(primary_key=True)
    alpha: Mapped[int] = mapped_column(nullable=False, default=1)
    beta: Mapped[int] = mapped_column(nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class EvalRun(Base):
    """One scored eval, with the config that produced it."""

    __tablename__ = "eval_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    eval_name: Mapped[str] = mapped_column(Text, nullable=False)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
