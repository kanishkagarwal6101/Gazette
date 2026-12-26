from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import Claim, ClaimResolution, TransferOutcome, TransferWindow
from app.resolve.claims import judge_claim, window_for

SUMMER = TransferWindow(
    name="2026-summer",
    opens_at=datetime(2026, 6, 14, 23, 0, tzinfo=timezone.utc),
    closes_at=datetime(2026, 9, 1, 22, 0, tzinfo=timezone.utc),
    source_url="https://example.test/summer",
)
AFTER_CLOSE = datetime(2026, 12, 23, tzinfo=timezone.utc)


def _claim(**overrides):
    values = dict(
        stage="bid",
        player_id=1,
        to_club_id=10,
        fee_text=None,
        claim_text="United have bid for the midfielder.",
        published_at=datetime(2026, 7, 1, tzinfo=timezone.utc),
    )
    values.update(overrides)
    return SimpleNamespace(**values)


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


def test_matching_outcome_makes_a_bid_true() -> None:
    judged = judge_claim(
        _claim(),
        windows=[SUMMER],
        outcomes=[_outcome()],
        now=AFTER_CLOSE,
    )
    assert judged == ("true", "2026-summer")


def test_move_to_another_club_makes_the_claim_false() -> None:
    judged = judge_claim(
        _claim(),
        windows=[SUMMER],
        outcomes=[_outcome(to_club_id=99)],
        now=AFTER_CLOSE,
    )
    assert judged == ("false", "2026-summer")


def test_unresolved_player_stays_pending() -> None:
    judged = judge_claim(
        _claim(player_id=None),
        windows=[SUMMER],
        outcomes=[_outcome()],
        now=AFTER_CLOSE,
    )
    assert judged == ("pending", "2026-summer")


def test_interest_is_not_a_prediction() -> None:
    judged = judge_claim(
        _claim(stage="interest"),
        windows=[SUMMER],
        outcomes=[_outcome()],
        now=AFTER_CLOSE,
    )
    assert judged is None


def test_loan_claim_matches_a_loan_outcome() -> None:
    judged = judge_claim(
        _claim(fee_text="loan", claim_text="He joined on loan."),
        windows=[SUMMER],
        outcomes=[_outcome(is_loan=True)],
        now=AFTER_CLOSE,
    )
    assert judged == ("true", "2026-summer")


def test_claim_before_the_window_opens_still_belongs_to_summer() -> None:
    published = datetime(2026, 6, 2, tzinfo=timezone.utc)
    assert window_for(published, [SUMMER]).name == "2026-summer"


def test_claim_after_the_window_closes_has_no_loaded_window() -> None:
    published = datetime(2026, 12, 4, tzinfo=timezone.utc)
    assert window_for(published, [SUMMER]) is None
    judged = judge_claim(
        _claim(published_at=published),
        windows=[SUMMER],
        outcomes=[_outcome()],
        now=AFTER_CLOSE,
    )
    assert judged == ("pending", None)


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


def test_stored_resolutions_are_true_false_or_pending(session) -> None:
    row = session.scalar(select(ClaimResolution).limit(1))
    if row is None:
        pytest.skip("Claim resolutions are not stored yet")
    outcomes = set(session.scalars(select(ClaimResolution.outcome)))
    assert outcomes <= {"true", "false", "pending"}
    claim = session.get(Claim, row.claim_id)
    assert claim is not None
    assert claim.stage in {"bid", "agreed"}
    window = session.scalar(select(TransferWindow).where(TransferWindow.name == "2026-summer"))
    assert window is not None
    assert session.scalar(select(TransferOutcome.id).limit(1)) is not None
