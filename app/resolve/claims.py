"""Mark bid and agreed claims true, false, or pending.

Ground truth is the completed-transfer table. A source cannot make its own
claim true by reporting the move as done. Only bid and agreed are predictions.
"""

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Claim, ClaimResolution, TransferOutcome, TransferWindow

SCORED_STAGES = {"bid", "agreed"}


@dataclass
class ResolveStats:
    claims: int = 0
    true: int = 0
    false: int = 0
    pending: int = 0
    skipped: int = 0


def is_loan_claim(fee_text: str | None, claim_text: str) -> bool:
    blob = f"{fee_text or ''} {claim_text}".casefold()
    return "loan" in blob


def window_for(published_at: datetime, windows: list[TransferWindow]) -> TransferWindow | None:
    """Return the window this claim belongs to.

    A claim published inside the official dates belongs to that window.
    A summer rumour published before the window opens still belongs to the
    upcoming window, because the registration period is what the rumour is about.
    """
    containing = [
        window
        for window in windows
        if window.opens_at <= published_at <= window.closes_at
    ]
    if containing:
        return containing[0]
    upcoming = [
        window
        for window in windows
        if published_at < window.opens_at and published_at <= window.closes_at
    ]
    if not upcoming:
        return None
    return min(upcoming, key=lambda window: window.opens_at)


def judge_claim(
    claim: Claim,
    *,
    windows: list[TransferWindow],
    outcomes: list[TransferOutcome],
    now: datetime,
) -> tuple[str, str | None] | None:
    """Return (outcome, window name), or None if the claim is not a prediction."""
    if claim.stage not in SCORED_STAGES:
        return None
    window = window_for(claim.published_at, windows)
    window_name = window.name if window is not None else None
    if claim.player_id is None or claim.to_club_id is None:
        return "pending", window_name
    if window is None:
        return "pending", None
    if now <= window.closes_at:
        return "pending", window.name

    loan = is_loan_claim(claim.fee_text, claim.claim_text)
    matched = any(
        outcome.player_id == claim.player_id
        and outcome.to_club_id == claim.to_club_id
        and outcome.window == window.name
        and outcome.is_loan is loan
        and outcome.completed_at <= window.closes_at
        for outcome in outcomes
    )
    return ("true" if matched else "false"), window.name


def resolve_claims(
    session: Session,
    *,
    extraction_version: str = "extract-v2",
    now: datetime | None = None,
) -> ResolveStats:
    clock = now or datetime.now(timezone.utc)
    windows = list(session.scalars(select(TransferWindow).order_by(TransferWindow.opens_at)))
    outcomes = list(session.scalars(select(TransferOutcome)))
    claims = list(
        session.scalars(
            select(Claim)
            .where(Claim.extraction_version == extraction_version)
            .order_by(Claim.id)
        )
    )
    stats = ResolveStats()
    for claim in claims:
        judged = judge_claim(claim, windows=windows, outcomes=outcomes, now=clock)
        if judged is None:
            stats.skipped += 1
            continue
        outcome, window_name = judged
        row = session.get(ClaimResolution, claim.id)
        if row is None:
            row = ClaimResolution(claim_id=claim.id, outcome=outcome, resolved_at=clock)
            session.add(row)
        row.outcome = outcome
        row.window = window_name
        row.resolved_at = clock
        stats.claims += 1
        setattr(stats, outcome, getattr(stats, outcome) + 1)
    session.flush()
    return stats
