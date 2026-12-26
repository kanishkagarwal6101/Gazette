"""Beta reliability update.

Resolution marks each scored claim true, false, or pending. This module
turns those marks into alpha and beta.
"""

from datetime import datetime, timezone

from sqlalchemy.orm import Session
from app.models import Article, Claim, ClaimResolution, SourceReliability

def prior() -> tuple[int, int]:
    """Return the starting (alpha, beta) for a source with no evidence yet."""
    return 1, 1



def apply_resolution(alpha: int, beta: int, outcome: str) -> tuple[int, int]:
    """Return the new (alpha, beta) after one resolved claim.

    true adds one hit. false adds one miss. pending changes nothing.
    """
    alpha += 1 if outcome == "true" else 0
    beta += 1 if outcome == "false" else 0
    return alpha, beta


def reliability(alpha: int, beta: int) -> float:
    """Return the mean of the Beta: the hit rate shown to a reader."""
    return alpha / (alpha + beta)


def rebuild(session: Session, *, now: datetime | None = None) -> int:
    """Reset every score to the prior, then apply each true or false resolution.

    Rebuild from scratch so running this twice does not double-count.
    Score the source on the original article. Score the journalist only when
    articles.journalist_id is set. Skip pending claims.

    Return how many true/false resolutions were applied.
    """
    clock = now or datetime.now(timezone.utc)

    resolutions = (
        session.query(ClaimResolution)
        .filter(ClaimResolution.outcome.in_(["true", "false"]))
        .all()
    )

    # Keyed by (entity_type, entity_id) so a source and a journalist
    # with the same numeric id never overwrite each other.
    scores: dict[tuple[str, int], tuple[float, float]] = {}

    def update(key: tuple[str, int], outcome: str) -> None:
        if key not in scores:
            scores[key] = prior()
        alpha, beta = scores[key]
        scores[key] = apply_resolution(alpha, beta, outcome)

    for resolution in resolutions:
        claim = session.get(Claim, resolution.claim_id)
        article = session.get(Article, claim.article_id)

        update(("source", article.source_id), resolution.outcome)
        if article.journalist_id is not None:
            update(("journalist", article.journalist_id), resolution.outcome)

    # Rebuild from scratch: clear old scores, then write the new ones.
    session.query(SourceReliability).delete()
    session.add_all(
        SourceReliability(
            entity_type=entity_type,
            entity_id=entity_id,
            alpha=alpha,
            beta=beta,
            updated_at=clock,
        )
        for (entity_type, entity_id), (alpha, beta) in scores.items()
    )
    session.flush()

    return len(resolutions)