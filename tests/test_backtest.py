from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import text

from app.backtest.replay import (
    VisibleClaim,
    claims_as_of,
    outcome_known_as_of,
    reliability_as_of,
    replay_clocks,
    rumour_came_true,
    score_day,
)
from app.backtest.score import brier_score, claim_probability, rumour_probability
from app.db import SessionLocal
from app.models import TransferWindow
from app.reliability.beta import prior, reliability

SUMMER = TransferWindow(
    name="2026-summer",
    opens_at=datetime(2026, 6, 14, 23, 0, tzinfo=timezone.utc),
    closes_at=datetime(2026, 9, 1, 22, 0, tzinfo=timezone.utc),
    source_url="https://example.test/summer",
)
DAY = datetime(2026, 7, 1, 23, 59, 59, tzinfo=timezone.utc)
AFTER_CLOSE = datetime(2026, 9, 1, 22, 0, tzinfo=timezone.utc)


def _claim(**overrides) -> VisibleClaim:
    values = dict(
        id=1,
        player_id=1,
        to_club_id=10,
        stage="agreed",
        fee_text=None,
        claim_text="A fee has been agreed.",
        published_at=datetime(2026, 6, 20, tzinfo=timezone.utc),
        source_id=2,
        is_loan=False,
    )
    values.update(overrides)
    return VisibleClaim(**values)


def _outcome(**overrides):
    values = dict(
        player_id=1,
        to_club_id=10,
        window="2026-summer",
        is_loan=False,
        completed_at=datetime(2026, 8, 8, tzinfo=timezone.utc),
    )
    values.update(overrides)
    return SimpleNamespace(**values)


def test_brier_is_zero_when_probabilities_match_outcomes() -> None:
    assert brier_score([(1.0, 1), (0.0, 0)]) == 0.0


def test_naive_baseline_brier_for_a_coin_flip_hit_rate() -> None:
    assert brier_score([(0.3, 1), (0.3, 0)]) == pytest.approx(0.29)


def test_rumour_probability_uses_the_strongest_claim() -> None:
    assert rumour_probability([0.2, 0.5, 0.4]) == 0.5


def test_agreed_claim_starts_higher_than_a_bid() -> None:
    alpha, beta = prior()
    assert claim_probability("agreed", alpha, beta) > claim_probability("bid", alpha, beta)
    assert claim_probability("agreed", alpha, beta) == 0.70 * reliability(alpha, beta)


def test_outcome_stays_hidden_until_completed_at() -> None:
    claim = _claim()
    known = outcome_known_as_of(
        claim, window=SUMMER, outcomes=[_outcome()], as_of=DAY
    )
    assert known == "pending"
    after = outcome_known_as_of(
        claim, window=SUMMER, outcomes=[_outcome()], as_of=AFTER_CLOSE
    )
    assert after == "true"


def test_reliability_as_of_ignores_a_future_completion() -> None:
    scores = reliability_as_of(
        [_claim()],
        window=SUMMER,
        windows=[SUMMER],
        outcomes=[_outcome()],
        as_of=DAY,
    )
    assert scores == {}
    closed = reliability_as_of(
        [_claim()],
        window=SUMMER,
        windows=[SUMMER],
        outcomes=[_outcome()],
        as_of=AFTER_CLOSE,
    )
    assert closed[2] == (2, 1)


def test_final_label_uses_the_closed_window() -> None:
    assert rumour_came_true(1, 10, False, window=SUMMER, outcomes=[_outcome()])
    assert not rumour_came_true(1, 99, False, window=SUMMER, outcomes=[_outcome()])


def test_day_score_does_not_use_a_later_claim() -> None:
    early = _claim(id=1, published_at=datetime(2026, 6, 20, tzinfo=timezone.utc))
    late = _claim(
        id=2,
        player_id=2,
        published_at=datetime(2026, 8, 1, tzinfo=timezone.utc),
    )
    day, pairs = score_day(
        [early, late],
        window=SUMMER,
        windows=[SUMMER],
        outcomes=[_outcome()],
        as_of=DAY,
    )
    assert day.rumours == 1
    assert len(pairs) == 1


def test_replay_clocks_end_at_the_window_close() -> None:
    clocks = replay_clocks(
        datetime(2026, 8, 31, 12, 0, tzinfo=timezone.utc),
        SUMMER.closes_at,
    )
    assert clocks[-1] == SUMMER.closes_at
    assert clocks[0].date().isoformat() == "2026-08-31"


@pytest.fixture
def session():
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
    except Exception as exc:
        pytest.skip(f"Postgres is not available: {exc}")
    try:
        yield db
    finally:
        db.rollback()
        db.close()


def test_claims_as_of_never_returns_a_future_claim(session) -> None:
    as_of = datetime(2026, 7, 1, 23, 59, 59, tzinfo=timezone.utc)
    rows = claims_as_of(session, as_of=as_of)
    if not rows:
        pytest.skip("Need stored extract-v2 bid or agreed claims")
    for row in rows:
        assert row.published_at <= as_of
    later = claims_as_of(
        session, as_of=datetime(2026, 12, 23, tzinfo=timezone.utc)
    )
    assert len(later) >= len(rows)
    assert any(row.published_at > as_of for row in later)
