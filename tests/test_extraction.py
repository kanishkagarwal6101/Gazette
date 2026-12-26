from app.extraction.extract import keep_claims
from app.extraction.schema import ExtractedClaim
from app.extraction.score import score_articles, score_claims


def _claim(**overrides) -> ExtractedClaim:
    data = {
        "player": "Elliot Anderson",
        "from_club": "Nottingham Forest",
        "to_club": "Manchester City",
        "fee_text": "£122m",
        "stage": "bid",
        "claim_text": "Manchester City have made a second bid worth £122m for Elliot Anderson",
    }
    data.update(overrides)
    return ExtractedClaim(**data)


def test_perfect_extraction_scores_f1_of_one() -> None:
    claim = _claim()
    score = score_claims([claim], [claim.model_dump()])
    assert score.f1 == 1.0
    assert score.precision == 1.0
    assert score.recall == 1.0


def test_wrong_stage_is_a_miss() -> None:
    gold = [_claim().model_dump()]
    predicted = [_claim(stage="interest")]
    score = score_claims(predicted, gold)
    assert score.true_positives == 0
    assert score.false_positives == 1
    assert score.false_negatives == 1
    assert score.f1 == 0.0


def test_score_does_not_match_claims_across_articles() -> None:
    claim = _claim().model_dump()
    score = score_articles({1: [claim]}, {2: [claim]})
    assert score.true_positives == 0
    assert score.false_positives == 1
    assert score.false_negatives == 1


def test_keep_claims_drops_a_paraphrase_and_keeps_the_stronger_stage() -> None:
    text = (
        "Manchester City have made a second bid worth £122m for Elliot Anderson. "
        "City are also interested in Elliot Anderson."
    )
    kept = keep_claims(
        [
            _claim(stage="interest", claim_text="City are also interested in Elliot Anderson."),
            _claim(),
            _claim(claim_text="City tabled a huge offer for Anderson"),
        ],
        text,
    )
    assert len(kept) == 1
    assert kept[0].stage == "bid"
    assert kept[0].claim_text.startswith("Manchester City have made")


def test_keep_claims_accepts_a_span_that_only_added_a_final_stop() -> None:
    text = "Brighton goalkeeper Bart Verbruggen is a target for Manchester United, plus more."
    kept = keep_claims(
        [
            _claim(
                player="Bart Verbruggen",
                from_club="Brighton",
                to_club="Manchester United",
                fee_text=None,
                stage="interest",
                claim_text="Brighton goalkeeper Bart Verbruggen is a target for Manchester United.",
            )
        ],
        text,
    )
    assert len(kept) == 1
    assert kept[0].claim_text == "Brighton goalkeeper Bart Verbruggen is a target for Manchester United"


def test_keep_claims_drops_a_current_club_in_brackets() -> None:
    text = "Striker: Harry Kane (Bayern Munich) scored 14 goals this season."
    kept = keep_claims(
        [
            _claim(
                player="Harry Kane",
                from_club=None,
                to_club="Bayern Munich",
                fee_text=None,
                stage="done",
                claim_text=text,
            )
        ],
        text,
    )
    assert kept == []
