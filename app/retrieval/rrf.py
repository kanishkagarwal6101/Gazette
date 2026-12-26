"""Merge ranked lists whose scores are not comparable.

Keyword rank and vector distance live on different scales.
Reciprocal Rank Fusion uses only each list's order: a hit at rank r
adds 1 / (k + r). A claim that ranks well on both lists rises.
"""

from collections import defaultdict

RRF_K = 60


def reciprocal_rank_fusion(
    ranked_lists: list[list[int]],
    *,
    k: int = RRF_K,
) -> list[tuple[int, float]]:
    """Return ids and fused scores, best first.

    Ranks are 1-based. Duplicate ids in one list keep their first rank.
    Ties break by id so the order is stable.
    """
    if k < 0:
        raise ValueError("k must be >= 0")

    scores: dict[int, float] = defaultdict(float)
    for ranked in ranked_lists:
        seen: set[int] = set()
        for rank, item_id in enumerate(ranked, start=1):
            if item_id in seen:
                continue
            seen.add(item_id)
            scores[item_id] += 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))
