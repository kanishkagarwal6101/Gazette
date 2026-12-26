from datetime import timedelta

import pytest
from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import Claim
from app.retrieval.claims import keyword_search, retrieve_claims, vector_search
from app.retrieval.rrf import reciprocal_rank_fusion


def test_rrf_prefers_a_claim_that_ranks_well_on_both_lists() -> None:
    fused = reciprocal_rank_fusion(
        [
            [10, 20, 30],
            [20, 40, 10],
        ]
    )
    assert [claim_id for claim_id, _score in fused][0] == 20
    scores = dict(fused)
    assert scores[20] > scores[10]
    assert scores[10] > scores[30]


def test_rrf_uses_one_based_ranks() -> None:
    fused = reciprocal_rank_fusion([[7]], k=60)
    assert fused == [(7, 1.0 / 61)]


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


def _indexed_claim(session) -> Claim:
    claim = session.scalar(
        select(Claim)
        .where(
            Claim.extraction_version == "extract-v2",
            Claim.embedding.is_not(None),
        )
        .order_by(Claim.id)
    )
    if claim is None:
        pytest.skip("No indexed extract-v2 claims are stored")
    return claim


def test_keyword_search_matches_a_question_that_shares_some_words(session) -> None:
    hits = keyword_search(session, "Manchester United midfield targets")
    assert hits


def test_keyword_search_hides_a_claim_the_day_before_it_was_published(session) -> None:
    claim = _indexed_claim(session)
    day_before = claim.published_at - timedelta(days=1)

    hidden = keyword_search(session, claim.claim_text, as_of=day_before)
    visible = keyword_search(session, claim.claim_text, as_of=claim.published_at)

    assert claim.id not in hidden
    assert claim.id in visible


def test_vector_search_hides_a_claim_the_day_before_it_was_published(session) -> None:
    claim = _indexed_claim(session)
    day_before = claim.published_at - timedelta(days=1)

    hidden = vector_search(session, claim.embedding, as_of=day_before)
    visible = vector_search(session, claim.embedding, as_of=claim.published_at)

    assert claim.id not in hidden
    assert visible[0] == claim.id


def test_hybrid_retrieval_returns_no_claim_newer_than_as_of(session) -> None:
    claim = _indexed_claim(session)
    hits = retrieve_claims(
        session,
        claim.claim_text,
        as_of=claim.published_at,
        query_vector=claim.embedding,
        limit=10,
    )
    assert hits
    assert all(hit.published_at <= claim.published_at for hit in hits)
    assert claim.id in {hit.id for hit in hits}
