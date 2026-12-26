from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app
from app.synthesis.abstain import abstention_reason, relevant_claims
from app.synthesis.brief import Briefing, Rumour, fallback_briefing, group_rumours
from app.synthesis.probability import (
    RECENCY_HALF_LIFE_DAYS,
    claim_probability,
    recency_weight,
    rumour_probability,
)
from app.synthesis.rerank import RankedClaim, rerank_claims

AS_OF = datetime(2026, 8, 1, 23, 59, 59, tzinfo=timezone.utc)


def _claim(**overrides) -> RankedClaim:
    values = dict(
        id=1,
        article_id=10,
        player_name="Elliot Anderson",
        from_club_name="Nottingham Forest",
        to_club_name="Manchester City",
        stage="agreed",
        claim_text="City have agreed a deal for Anderson.",
        published_at=datetime(2026, 7, 28, tzinfo=timezone.utc),
        retrieval_score=0.02,
        source_id=2,
        source_name="The Guardian",
        url="https://example.test/anderson",
        player_id=1,
        to_club_id=10,
        alpha=97,
        beta=58,
        reliability=0.0,
        rank_score=0.0,
        probability=0.4,
    )
    values.update(overrides)
    return RankedClaim(**values)


def test_newer_claim_gets_a_higher_recency_weight() -> None:
    newer = recency_weight(AS_OF - timedelta(days=1), AS_OF)
    older = recency_weight(AS_OF - timedelta(days=RECENCY_HALF_LIFE_DAYS), AS_OF)
    assert newer > older
    assert older == 0.5


def test_rerank_prefers_the_newer_reliable_claim() -> None:
    older = _claim(
        id=1,
        published_at=AS_OF - timedelta(days=20),
        retrieval_score=0.03,
        alpha=97,
        beta=58,
    )
    newer = _claim(
        id=2,
        published_at=AS_OF - timedelta(days=1),
        retrieval_score=0.02,
        alpha=97,
        beta=58,
    )
    ranked = rerank_claims([older, newer], as_of=AS_OF)
    assert [claim.id for claim in ranked] == [2, 1]


def test_abstain_when_no_claims_were_retrieved() -> None:
    assert abstention_reason([], as_of=AS_OF) == "thin"


def test_abstain_when_the_newest_claim_is_older_than_fourteen_days() -> None:
    stale = _claim(published_at=AS_OF - timedelta(days=15))
    assert abstention_reason([stale], as_of=AS_OF) == "stale"


def test_fresh_claim_is_answerable() -> None:
    fresh = _claim(published_at=AS_OF - timedelta(days=3))
    assert abstention_reason([fresh], as_of=AS_OF) is None


def test_united_question_drops_a_manchester_city_claim() -> None:
    united = _claim(
        player_name="Youri Tielemans",
        to_club_name="Manchester United",
        claim_text="United are in talks for Tielemans.",
    )
    city = _claim(
        id=2,
        player_name="Ayyoub Bouaddi",
        to_club_name="Manchester City",
        claim_text="City are closing in on Bouaddi.",
        stage="agreed",
    )
    kept = relevant_claims(
        "What's the latest on Manchester United midfield targets?",
        [united, city],
    )
    assert [claim.player_name for claim in kept] == ["Youri Tielemans"]


def test_midfield_question_drops_a_named_winger() -> None:
    midfielder = _claim(
        player_name="Youri Tielemans",
        to_club_name="Manchester United",
        claim_text="United want the midfielder Tielemans.",
    )
    winger = _claim(
        id=2,
        player_name="Francisco Conceicao",
        to_club_name="Manchester United",
        claim_text="United want the Portugal winger Conceicao.",
    )
    kept = relevant_claims(
        "What's the latest on Manchester United midfield targets?",
        [midfielder, winger],
    )
    assert [claim.player_name for claim in kept] == ["Youri Tielemans"]


def test_abstain_when_retrieved_claims_do_not_match_the_question() -> None:
    unrelated = _claim(
        player_name="Lucas Herrington",
        to_club_name="Hull City",
        claim_text="Herrington completed a move to Hull City.",
        published_at=AS_OF - timedelta(days=2),
    )
    assert (
        abstention_reason(
            [unrelated],
            as_of=AS_OF,
            question="xyzzy quux transfer of nobody",
        )
        == "thin"
    )


def test_agreed_claim_outranks_interest_on_probability() -> None:
    agreed = claim_probability("agreed", 1, 1, AS_OF, AS_OF)
    interest = claim_probability("interest", 1, 1, AS_OF, AS_OF)
    assert agreed > interest
    assert rumour_probability([interest, agreed]) == agreed


def test_group_rumours_keeps_a_citation_for_every_claim() -> None:
    rumours = group_rumours(
        [
            _claim(id=1, probability=0.3),
            _claim(id=2, probability=0.4, claim_text="City closed the deal."),
        ]
    )
    assert len(rumours) == 1
    assert rumours[0].probability == 0.4
    assert rumours[0].player_id == 1
    assert {citation.claim_id for citation in rumours[0].claims} == {1, 2}


def test_fallback_briefing_repeats_the_computed_probability() -> None:
    briefing = Briefing(
        question="Anderson to City?",
        as_of=AS_OF,
        abstained=False,
        reason=None,
        briefing="",
        rumours=group_rumours([_claim(probability=0.41)]),
    )
    text = fallback_briefing(briefing)
    assert "41%" in text
    assert "Manchester City" in text
    assert "cited claims" in text
    assert "https://example.test/anderson" not in text


def test_group_rumours_keeps_the_probability_parts() -> None:
    rumours = group_rumours(
        [_claim(stage="agreed", reliability=0.63, recency=0.18, probability=0.08)]
    )
    assert rumours[0].stage == "agreed"
    assert rumours[0].reliability == 0.63
    assert rumours[0].recency == 0.18
    assert rumours[0].stage_base == 0.70


def test_ask_returns_health_compatible_json(monkeypatch) -> None:
    def fake_build(session, question, **kwargs):
        return Briefing(
            question=question,
            as_of=AS_OF,
            abstained=True,
            reason="thin",
            briefing="The evidence is too thin to answer.",
            rumours=[],
        )

    monkeypatch.setattr("app.main.build_briefing", fake_build)
    client = TestClient(app)
    response = client.post("/ask", json={"question": "United midfield targets?"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["abstained"] is True
    assert payload["reason"] == "thin"
    assert payload["rumours"] == []


def test_ask_includes_player_id_on_each_rumour(monkeypatch) -> None:
    def fake_build(session, question, **kwargs):
        return Briefing(
            question=question,
            as_of=AS_OF,
            abstained=False,
            reason=None,
            briefing="Anderson to City.",
            rumours=[
                Rumour(
                    player="Elliot Anderson",
                    to_club="Manchester City",
                    probability=0.4,
                    claims=[],
                    player_id=12,
                )
            ],
        )

    monkeypatch.setattr("app.main.build_briefing", fake_build)
    client = TestClient(app)
    response = client.post("/ask", json={"question": "Anderson to City?"})
    assert response.status_code == 200
    rumour = response.json()["rumours"][0]
    assert rumour["player_id"] == 12
    assert rumour["player"] == "Elliot Anderson"
