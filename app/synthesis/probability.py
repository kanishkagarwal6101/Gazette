"""Rumour probability from stage, reliability, and recency.

The language model never invents these numbers.
"""

from datetime import datetime

from app.reliability.beta import reliability

STAGE_BASE = {
    "interest": 0.15,
    "talks": 0.25,
    "bid": 0.40,
    "agreed": 0.70,
    "done": 0.85,
}
RECENCY_HALF_LIFE_DAYS = 30.0
MAX_PROBABILITY = 0.95


def age_days(published_at: datetime, as_of: datetime) -> float:
    seconds = (as_of - published_at).total_seconds()
    return max(0.0, seconds / 86400)


def recency_weight(published_at: datetime, as_of: datetime) -> float:
    """Halve the weight every RECENCY_HALF_LIFE_DAYS."""
    return 0.5 ** (age_days(published_at, as_of) / RECENCY_HALF_LIFE_DAYS)


def claim_probability(
    stage: str,
    alpha: int,
    beta: int,
    published_at: datetime,
    as_of: datetime,
) -> float:
    base = STAGE_BASE.get(stage, 0.0)
    score = base * reliability(alpha, beta) * recency_weight(published_at, as_of)
    return min(MAX_PROBABILITY, score)


def rumour_probability(claim_scores: list[float]) -> float:
    if not claim_scores:
        return 0.0
    return max(claim_scores)
