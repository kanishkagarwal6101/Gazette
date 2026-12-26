"""Rerank retrieved claims by recency and source reliability."""

from dataclasses import dataclass
from datetime import datetime

from app.reliability.beta import reliability
from app.synthesis.probability import recency_weight


@dataclass
class RankedClaim:
    id: int
    article_id: int
    player_name: str
    from_club_name: str | None
    to_club_name: str
    stage: str
    claim_text: str
    published_at: datetime
    retrieval_score: float
    source_id: int
    source_name: str
    url: str
    player_id: int | None
    to_club_id: int | None
    alpha: int
    beta: int
    reliability: float
    rank_score: float
    probability: float
    recency: float = 1.0


def rerank_claims(claims: list[RankedClaim], *, as_of: datetime) -> list[RankedClaim]:
    """Newer, more reliable claims rise. Retrieval score still counts."""
    ranked: list[RankedClaim] = []
    for claim in claims:
        rel = reliability(claim.alpha, claim.beta)
        recency = recency_weight(claim.published_at, as_of)
        claim.reliability = rel
        claim.recency = recency
        claim.rank_score = claim.retrieval_score * recency * rel
        ranked.append(claim)
    ranked.sort(key=lambda item: (item.rank_score, item.published_at, item.id), reverse=True)
    return ranked
