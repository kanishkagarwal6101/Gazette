"""Beta update rules."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import SourceReliability
from app.reliability.beta import apply_resolution, prior, rebuild, reliability


def test_prior_is_one_and_one() -> None:
    assert prior() == (1, 1)


def test_true_adds_one_to_alpha() -> None:
    alpha, beta = prior()
    alpha, beta = apply_resolution(alpha, beta, "true")
    assert alpha == 2
    assert beta == 1


def test_false_adds_one_to_beta() -> None:
    alpha, beta = prior()
    alpha, beta = apply_resolution(alpha, beta, "false")
    assert alpha == 1
    assert beta == 2    


def test_pending_changes_nothing() -> None:
    alpha, beta = prior()
    alpha, beta = apply_resolution(alpha, beta, "pending")
    assert alpha == 1
    assert beta == 1


def test_reliability_of_the_prior_is_one_half() -> None:
    assert reliability(*prior()) == 0.5


def test_two_trues_and_one_false_from_the_prior() -> None:
    alpha, beta = prior()
    alpha, beta = apply_resolution(alpha, beta, "true")
    alpha, beta = apply_resolution(alpha, beta, "true")
    alpha, beta = apply_resolution(alpha, beta, "false")
    assert alpha == 3
    assert beta == 2
    assert reliability(alpha, beta) == 0.6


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


def test_rebuild_twice_does_not_double_count(session) -> None:
    """Rebuilding twice must give the same scores as rebuilding once."""

    def snapshot() -> dict[tuple[str, int], tuple[float, float]]:
        rows = session.execute(select(SourceReliability)).scalars().all()
        return {(r.entity_type, r.entity_id): (r.alpha, r.beta) for r in rows}

    applied = rebuild(session)
    if applied == 0:
        pytest.skip("no true/false claim_resolutions in this corpus")

    first = snapshot()

    rebuild(session)
    second = snapshot()

    # Same keys, same alpha/beta pairs: nothing was counted twice.
    assert second == first

    # Known value for this corpus: The Guardian is source id 2.
    assert first[("source", 2)] == (97, 58)
