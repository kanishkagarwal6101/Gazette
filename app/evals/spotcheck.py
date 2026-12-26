"""Build a citation spot-check sheet from live briefings."""

from sqlalchemy.orm import Session

from app.evals.faithfulness import score_briefing
from app.evals.queries import parse_as_of
from app.synthesis.brief import build_briefing


def build_spotcheck_rows(
    session: Session,
    queries: list[dict],
    *,
    api_key: str,
    embedding_model: str,
    synthesis_model: str,
) -> list[dict]:
    rows: list[dict] = []
    answerable = [query for query in queries if not query.get("should_abstain")]
    for query in answerable:
        briefing = build_briefing(
            session,
            query["question"],
            as_of=parse_as_of(query["as_of"]),
            api_key=api_key,
            embedding_model=embedding_model,
            synthesis_model=synthesis_model,
            write_prose=True,
        )
        scored = score_briefing(briefing) if not briefing.abstained else {"details": []}
        detail_by_id = {item["claim_id"]: item for item in scored.get("details", [])}
        if briefing.abstained:
            rows.append(
                {
                    "query_id": query["id"],
                    "question": query["question"],
                    "as_of": query["as_of"],
                    "abstained": True,
                    "briefing": briefing.briefing,
                    "claim_id": None,
                    "claim_text": None,
                    "url": None,
                    "auto_faithful": False,
                    "human_faithful": None,
                    "note": briefing.reason,
                    "labeler": "gazette-draft",
                }
            )
            continue
        for rumour in briefing.rumours:
            for citation in rumour.claims:
                detail = detail_by_id.get(citation.claim_id, {})
                rows.append(
                    {
                        "query_id": query["id"],
                        "question": query["question"],
                        "as_of": query["as_of"],
                        "abstained": False,
                        "briefing": briefing.briefing,
                        "player": rumour.player,
                        "to_club": rumour.to_club,
                        "claim_id": citation.claim_id,
                        "claim_text": citation.claim_text,
                        "url": citation.url,
                        "source": citation.source,
                        "auto_complete": detail.get("complete"),
                        "auto_supports": detail.get("supports"),
                        "auto_cited": detail.get("cited"),
                        "auto_faithful": detail.get("faithful"),
                        "human_faithful": None,
                        "note": "",
                        "labeler": "gazette-draft",
                    }
                )
    return rows
