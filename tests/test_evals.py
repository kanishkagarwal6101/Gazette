from datetime import datetime, timezone

from app.evals.retrieval import ndcg_at_k, recall_at_k
from app.evals.faithfulness import (
    briefing_cites_claim,
    citation_complete,
    claim_supports_rumour,
    score_briefing,
)
from app.evals.queries import load_queries
from app.synthesis.brief import Briefing, Citation, Rumour
from app.synthesis.abstain import relevant_claims
from app.synthesis.rerank import RankedClaim

AS_OF = datetime(2026, 8, 15, 23, 59, 59, tzinfo=timezone.utc)


def _citation(**overrides) -> Citation:
    values = dict(
        claim_id=1,
        claim_text="City have agreed a deal for Elliot Anderson.",
        stage="agreed",
        source="The Guardian",
        url="https://example.test/anderson",
        published_at=AS_OF,
        reliability=0.6,
        probability=0.4,
    )
    values.update(overrides)
    return Citation(**values)


def test_recall_and_ndcg_reward_a_relevant_hit_at_rank_one() -> None:
    relevant = [10, 20]
    retrieved = [10, 99, 98]
    assert recall_at_k(retrieved, relevant, k=10) == 0.5
    assert ndcg_at_k(retrieved, relevant, k=10) > ndcg_at_k([99, 10], relevant, k=10)


def test_labelled_eval_queries_cover_answer_and_abstain() -> None:
    rows = load_queries()
    assert len(rows) >= 10
    assert any(row["should_abstain"] for row in rows)
    assert any(not row["should_abstain"] for row in rows)


def test_complete_citation_supports_its_rumour() -> None:
    citation = _citation()
    rumour = Rumour(
        player="Elliot Anderson",
        to_club="Manchester City",
        probability=0.4,
        claims=[citation],
    )
    assert citation_complete(citation)
    assert claim_supports_rumour(rumour, citation)


def test_briefing_is_faithful_when_it_repeats_the_url() -> None:
    citation = _citation()
    briefing = Briefing(
        question="Anderson to City?",
        as_of=AS_OF,
        abstained=False,
        reason=None,
        briefing="Anderson to City is 40% likely. https://example.test/anderson",
        rumours=[
            Rumour(
                player="Elliot Anderson",
                to_club="Manchester City",
                probability=0.4,
                claims=[citation],
            )
        ],
    )
    scored = score_briefing(briefing)
    assert scored["faithfulness"] == 1.0
    assert briefing_cites_claim(briefing.briefing, citation)


def test_briefing_fails_when_the_citation_is_missing() -> None:
    citation = _citation()
    assert not briefing_cites_claim("Anderson might join City.", citation)


def test_short_briefing_stays_faithful_when_the_card_keeps_the_citation() -> None:
    citation = _citation()
    briefing = Briefing(
        question="Anderson to City?",
        as_of=AS_OF,
        abstained=False,
        reason=None,
        briefing="Anderson to City is the strongest match.",
        rumours=[
            Rumour(
                player="Elliot Anderson",
                to_club="Manchester City",
                probability=0.4,
                claims=[citation],
            )
        ],
    )
    scored = score_briefing(briefing)
    assert scored["faithfulness"] == 1.0


def test_named_player_query_drops_other_players() -> None:
    tielemans = RankedClaim(
        id=1,
        article_id=1,
        player_name="Youri Tielemans",
        from_club_name="Aston Villa",
        to_club_name="Manchester United",
        stage="talks",
        claim_text="United are in talks for Tielemans.",
        published_at=AS_OF,
        retrieval_score=0.02,
        source_id=2,
        source_name="The Guardian",
        url="https://example.test/tielemans",
        player_id=1,
        to_club_id=2,
        alpha=1,
        beta=1,
        reliability=0.5,
        rank_score=0.01,
        probability=0.2,
    )
    watkins = RankedClaim(
        id=2,
        article_id=2,
        player_name="Ollie Watkins",
        from_club_name="Aston Villa",
        to_club_name="Manchester United",
        stage="interest",
        claim_text="United are interested in Watkins.",
        published_at=AS_OF,
        retrieval_score=0.02,
        source_id=2,
        source_name="The Guardian",
        url="https://example.test/watkins",
        player_id=3,
        to_club_id=2,
        alpha=1,
        beta=1,
        reliability=0.5,
        rank_score=0.01,
        probability=0.1,
    )
    kept = relevant_claims("Youri Tielemans to Manchester United?", [tielemans, watkins])
    assert [claim.player_name for claim in kept] == ["Youri Tielemans"]
    mars = relevant_claims("Haaland to Mars Athletic?", [tielemans])
    assert mars == []
