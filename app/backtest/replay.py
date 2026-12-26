"""Replay a closed window one day at a time.

On each day the harness may use only claims published by that day, and only
outcomes already completed by that day when it scores source reliability.
The rumour label itself is the final window result: did the player join
that club before the window shut?
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.backtest.score import (
    NAIVE_BASELINE,
    brier_score,
    claim_probability,
    rumour_probability,
)
from app.models import TransferOutcome, TransferWindow
from app.reliability.beta import apply_resolution, prior
from app.resolve.claims import SCORED_STAGES, is_loan_claim, window_for
from app.retrieval.as_of import as_of_sql, resolve_as_of

DEFAULT_VERSION = "extract-v2"


@dataclass(frozen=True)
class VisibleClaim:
    id: int
    player_id: int
    to_club_id: int
    stage: str
    fee_text: str | None
    claim_text: str
    published_at: datetime
    source_id: int
    is_loan: bool


@dataclass
class DayScore:
    as_of: datetime
    rumours: int
    hits: int
    brier: float
    naive_brier: float


@dataclass
class WindowBacktest:
    window: str
    days: list[DayScore] = field(default_factory=list)
    predictions: int = 0
    hits: int = 0
    brier: float = 0.0
    naive_brier: float = 0.0
    close_brier: float = 0.0
    close_naive_brier: float = 0.0
    close_rumours: int = 0
    close_hits: int = 0


def end_of_day(day: date) -> datetime:
    return datetime.combine(day, time(23, 59, 59), tzinfo=timezone.utc)


def replay_clocks(start: datetime, close: datetime) -> list[datetime]:
    """Return one as-of clock per UTC day, ending at the window close."""
    clocks: list[datetime] = []
    day = start.astimezone(timezone.utc).date()
    last = close.astimezone(timezone.utc).date()
    while day <= last:
        clock = end_of_day(day)
        if clock > close:
            clock = close
        clocks.append(clock)
        day += timedelta(days=1)
    return clocks


def claims_as_of(
    session: Session,
    *,
    as_of: datetime,
    extraction_version: str = DEFAULT_VERSION,
) -> list[VisibleClaim]:
    """Load scored claims published by as_of. The cut is applied in SQL."""
    clock = resolve_as_of(as_of)
    rows = session.execute(
        text(
            f"""
            SELECT c.id, c.player_id, c.to_club_id, c.stage, c.fee_text,
                   c.claim_text, c.published_at, a.source_id
            FROM claims c
            JOIN articles a ON a.id = c.article_id
            WHERE c.extraction_version = :version
              AND c.stage IN ('bid', 'agreed')
              AND c.player_id IS NOT NULL
              AND c.to_club_id IS NOT NULL
              AND c.{as_of_sql()}
            ORDER BY c.published_at, c.id
            """
        ),
        {"version": extraction_version, "as_of": clock},
    )
    visible: list[VisibleClaim] = []
    for row in rows:
        visible.append(
            VisibleClaim(
                id=row.id,
                player_id=row.player_id,
                to_club_id=row.to_club_id,
                stage=row.stage,
                fee_text=row.fee_text,
                claim_text=row.claim_text,
                published_at=row.published_at,
                source_id=row.source_id,
                is_loan=is_loan_claim(row.fee_text, row.claim_text),
            )
        )
    return visible


def outcome_known_as_of(
    claim: VisibleClaim,
    *,
    window: TransferWindow,
    outcomes: list[TransferOutcome],
    as_of: datetime,
) -> str:
    """Judge one claim using only outcomes completed by as_of."""
    matched_now = any(
        outcome.player_id == claim.player_id
        and outcome.to_club_id == claim.to_club_id
        and outcome.window == window.name
        and outcome.is_loan is claim.is_loan
        and outcome.completed_at <= as_of
        and outcome.completed_at <= window.closes_at
        for outcome in outcomes
    )
    if matched_now:
        return "true"
    if as_of >= window.closes_at:
        return "false"
    return "pending"


def rumour_came_true(
    player_id: int,
    to_club_id: int,
    is_loan: bool,
    *,
    window: TransferWindow,
    outcomes: list[TransferOutcome],
) -> bool:
    return any(
        outcome.player_id == player_id
        and outcome.to_club_id == to_club_id
        and outcome.window == window.name
        and outcome.is_loan is is_loan
        and outcome.completed_at <= window.closes_at
        for outcome in outcomes
    )


def reliability_as_of(
    claims: list[VisibleClaim],
    *,
    window: TransferWindow,
    windows: list[TransferWindow],
    outcomes: list[TransferOutcome],
    as_of: datetime,
) -> dict[int, tuple[int, int]]:
    """Rebuild each source's Beta from resolutions known by as_of."""
    scores: dict[int, tuple[int, int]] = {}
    for claim in claims:
        claim_window = window_for(claim.published_at, windows)
        if claim_window is None or claim_window.name != window.name:
            continue
        outcome = outcome_known_as_of(
            claim, window=window, outcomes=outcomes, as_of=as_of
        )
        if outcome not in {"true", "false"}:
            continue
        alpha, beta = scores.get(claim.source_id, prior())
        scores[claim.source_id] = apply_resolution(alpha, beta, outcome)
    return scores


def _window_claims(
    claims: list[VisibleClaim],
    *,
    window: TransferWindow,
    windows: list[TransferWindow],
    as_of: datetime | None = None,
) -> list[VisibleClaim]:
    kept: list[VisibleClaim] = []
    for claim in claims:
        if claim.stage not in SCORED_STAGES:
            continue
        if as_of is not None and claim.published_at > as_of:
            continue
        claim_window = window_for(claim.published_at, windows)
        if claim_window is not None and claim_window.name == window.name:
            kept.append(claim)
    return kept


def score_day(
    claims: list[VisibleClaim],
    *,
    window: TransferWindow,
    windows: list[TransferWindow],
    outcomes: list[TransferOutcome],
    as_of: datetime,
) -> tuple[DayScore, list[tuple[float, int]]]:
    visible = _window_claims(claims, window=window, windows=windows, as_of=as_of)
    source_scores = reliability_as_of(
        visible,
        window=window,
        windows=windows,
        outcomes=outcomes,
        as_of=as_of,
    )
    grouped: dict[tuple[int, int, bool], list[float]] = {}
    for claim in visible:
        alpha, beta = source_scores.get(claim.source_id, prior())
        key = (claim.player_id, claim.to_club_id, claim.is_loan)
        grouped.setdefault(key, []).append(
            claim_probability(claim.stage, alpha, beta)
        )

    pairs: list[tuple[float, int]] = []
    hits = 0
    for (player_id, to_club_id, is_loan), scores in grouped.items():
        probability = rumour_probability(scores)
        happened = rumour_came_true(
            player_id,
            to_club_id,
            is_loan,
            window=window,
            outcomes=outcomes,
        )
        label = 1 if happened else 0
        hits += label
        pairs.append((probability, label))

    naive_pairs = [(NAIVE_BASELINE, label) for _probability, label in pairs]
    day = DayScore(
        as_of=as_of,
        rumours=len(pairs),
        hits=hits,
        brier=brier_score(pairs),
        naive_brier=brier_score(naive_pairs),
    )
    return day, pairs


def run_window_backtest(
    session: Session,
    window: TransferWindow,
    *,
    windows: list[TransferWindow],
    outcomes: list[TransferOutcome],
    extraction_version: str = DEFAULT_VERSION,
) -> WindowBacktest:
    """Replay one closed window from its first visible claim through close."""
    first_claims = claims_as_of(
        session, as_of=window.closes_at, extraction_version=extraction_version
    )
    window_claims = _window_claims(first_claims, window=window, windows=windows)
    if not window_claims:
        start = window.opens_at
    else:
        start = min(claim.published_at for claim in window_claims)

    result = WindowBacktest(window=window.name)
    all_pairs: list[tuple[float, int]] = []
    for clock in replay_clocks(start, window.closes_at):
        visible = claims_as_of(
            session, as_of=clock, extraction_version=extraction_version
        )
        day, pairs = score_day(
            visible,
            window=window,
            windows=windows,
            outcomes=outcomes,
            as_of=clock,
        )
        result.days.append(day)
        all_pairs.extend(pairs)

    result.predictions = len(all_pairs)
    result.hits = sum(label for _probability, label in all_pairs)
    result.brier = brier_score(all_pairs)
    result.naive_brier = brier_score(
        [(NAIVE_BASELINE, label) for _probability, label in all_pairs]
    )
    if result.days:
        close_day = result.days[-1]
        result.close_rumours = close_day.rumours
        result.close_hits = close_day.hits
        result.close_brier = close_day.brier
        result.close_naive_brier = close_day.naive_brier
    return result


def run_backtest(
    session: Session,
    *,
    window_name: str | None = None,
    extraction_version: str = DEFAULT_VERSION,
    now: datetime | None = None,
) -> list[WindowBacktest]:
    """Replay every loaded window that has already closed."""
    clock = now or datetime.now(timezone.utc)
    windows = list(session.scalars(select(TransferWindow).order_by(TransferWindow.opens_at)))
    outcomes = list(session.scalars(select(TransferOutcome)))
    results: list[WindowBacktest] = []
    for window in windows:
        if window_name and window.name != window_name:
            continue
        if clock <= window.closes_at:
            continue
        results.append(
            run_window_backtest(
                session,
                window,
                windows=windows,
                outcomes=outcomes,
                extraction_version=extraction_version,
            )
        )
    return results


