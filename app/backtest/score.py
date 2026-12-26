"""Probability and Brier maths for the backtest.

These numbers stay in code. The language model never invents them.
"""

from app.reliability.beta import reliability

# Stronger stages start higher. Reliability then scales the claim.
STAGE_BASE = {"bid": 0.40, "agreed": 0.70}
NAIVE_BASELINE = 0.30


def claim_probability(stage: str, alpha: int, beta: int) -> float:
    """Return one claim's probability from its stage and the source Beta."""
    base = STAGE_BASE.get(stage)
    if base is None:
        return 0.0
    return base * reliability(alpha, beta)


def rumour_probability(claim_scores: list[float]) -> float:
    """A rumour is as likely as its strongest visible claim."""
    if not claim_scores:
        return 0.0
    return max(claim_scores)


def brier_score(pairs: list[tuple[float, int]]) -> float:
    """Mean squared error of predicted probability against 0/1 outcomes."""
    if not pairs:
        return 0.0
    return sum((probability - outcome) ** 2 for probability, outcome in pairs) / len(pairs)
