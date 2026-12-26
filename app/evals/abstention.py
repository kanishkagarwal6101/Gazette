"""Score whether /ask abstains when it should and answers when it can."""

from sqlalchemy.orm import Session

from app.evals.queries import parse_as_of
from app.synthesis.brief import build_briefing


def score_abstention(
    session: Session,
    queries: list[dict],
    *,
    api_key: str,
    embedding_model: str,
) -> dict:
    rows = []
    correct = 0
    for query in queries:
        briefing = build_briefing(
            session,
            query["question"],
            as_of=parse_as_of(query["as_of"]),
            api_key=api_key,
            embedding_model=embedding_model,
            write_prose=False,
        )
        expected = bool(query["should_abstain"])
        matched = briefing.abstained is expected
        if matched and expected and query.get("reason"):
            matched = briefing.reason == query["reason"]
        correct += int(matched)
        rows.append(
            {
                "id": query["id"],
                "question": query["question"],
                "as_of": query["as_of"],
                "expected_abstain": expected,
                "expected_reason": query.get("reason"),
                "abstained": briefing.abstained,
                "reason": briefing.reason,
                "correct": matched,
            }
        )
    total = len(queries)
    return {
        "queries": total,
        "correct": correct,
        "accuracy": round(correct / total, 4) if total else 0.0,
        "rows": rows,
    }
