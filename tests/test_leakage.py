"""Fail if retrieval returns a claim published after as_of."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import Claim
from app.retrieval.as_of import as_of_sql, resolve_as_of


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


def test_resolve_as_of_defaults_to_now() -> None:
    before = datetime.now(timezone.utc)
    clock = resolve_as_of(None)
    after = datetime.now(timezone.utc)
    assert clock.tzinfo is not None
    assert before <= clock <= after     
    assert clock.tzinfo == timezone.utc

def test_no_claim_newer_than_as_of_is_returned(session) -> None:
    as_of = datetime.now(timezone.utc)
    result = session.execute(
        select(Claim.id, Claim.published_at)
        .where(Claim.extraction_version == "extract-v2")
        .where(text(as_of_sql())), {"as_of": as_of}
    ).fetchall()
    for id, published_at in result:
        assert published_at <= as_of
        if published_at > as_of:
            pytest.fail(f"Claim {id} published after as_of {as_of}")


def test_a_claim_is_hidden_the_day_before_it_was_published(session) -> None:
    claim = session.scalar(
        select(Claim)
        .where(Claim.extraction_version == "extract-v2")
        .order_by(Claim.id)
    )
    if claim is None:
        pytest.skip("Need stored extract-v2 claims")

    day_before = claim.published_at - timedelta(days=1)
    result = session.execute(
        select(Claim.id, Claim.published_at)
        .where(Claim.extraction_version == "extract-v2")
        .where(text(as_of_sql())), {"as_of": day_before}
    )
    for id, published_at in result:
        assert published_at <= day_before
        if published_at > day_before:
            pytest.fail(f"Claim {id} published after day_before {day_before}")
    result = session.execute(
        select(Claim.id, Claim.published_at)
        .where(Claim.extraction_version == "extract-v2")
        .where(text(as_of_sql())), {"as_of": claim.published_at}
    )
    for id, published_at in result:
        assert published_at <= claim.published_at
        if published_at > claim.published_at:
            pytest.fail(f"Claim {id} published after claim.published_at {claim.published_at}")
