"""Run one named eval and return metrics plus config."""

from sqlalchemy.orm import Session

from app.backtest.replay import run_backtest
from app.backtest.score import NAIVE_BASELINE
from app.evals.abstention import score_abstention
from app.evals.faithfulness import score_briefing
from app.evals.paths import score_paths
from app.evals.queries import RETRIEVAL_LABELS, load_queries, parse_as_of
from app.evals.retrieval import score_retrieval
from app.synthesis.brief import build_briefing


def run_faithfulness(
    session: Session,
    queries: list[dict],
    *,
    api_key: str,
    embedding_model: str,
    synthesis_model: str,
) -> dict:
    answerable = [query for query in queries if not query["should_abstain"]]
    rows = []
    citations = 0
    faithful = 0
    answered = 0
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
        if briefing.abstained:
            rows.append(
                {
                    "id": query["id"],
                    "abstained": True,
                    "citations": 0,
                    "faithfulness": 0.0,
                }
            )
            continue
        answered += 1
        scored = score_briefing(briefing)
        citations += scored["citations"]
        faithful += scored["faithful"]
        rows.append(
            {
                "id": query["id"],
                "abstained": False,
                "citations": scored["citations"],
                "faithful": scored["faithful"],
                "faithfulness": scored["faithfulness"],
            }
        )
    return {
        "queries": len(answerable),
        "answered": answered,
        "citations": citations,
        "faithful": faithful,
        "faithfulness": round(faithful / citations, 4) if citations else 0.0,
        "rows": rows,
    }


def run_calibration(session: Session, *, extraction_version: str = "extract-v2") -> dict:
    results = run_backtest(session, extraction_version=extraction_version)
    windows = []
    for row in results:
        windows.append(
            {
                "window": row.window,
                "predictions": row.predictions,
                "hits": row.hits,
                "brier": round(row.brier, 4),
                "naive_brier": round(row.naive_brier, 4),
                "beats_naive": row.brier < row.naive_brier,
            }
        )
    return {
        "naive_baseline": NAIVE_BASELINE,
        "windows": windows,
    }


def run_named_eval(
    session: Session,
    name: str,
    *,
    api_key: str,
    embedding_model: str,
    synthesis_model: str,
) -> tuple[dict, dict]:
    queries = load_queries()
    if name == "abstention":
        metrics = score_abstention(
            session,
            queries,
            api_key=api_key,
            embedding_model=embedding_model,
        )
        config = {"queries": len(queries), "write_prose": False}
        return config, metrics
    if name == "citation_faithfulness":
        metrics = run_faithfulness(
            session,
            queries,
            api_key=api_key,
            embedding_model=embedding_model,
            synthesis_model=synthesis_model,
        )
        config = {"queries": metrics["queries"], "write_prose": True}
        return config, metrics
    if name == "calibration":
        metrics = run_calibration(session)
        config = {"extraction_version": "extract-v2", "naive_baseline": NAIVE_BASELINE}
        return config, metrics
    if name == "claims_vs_chunks":
        retrieval_queries = load_queries(RETRIEVAL_LABELS)
        metrics = score_paths(
            session,
            retrieval_queries,
            api_key=api_key,
            embedding_model=embedding_model,
        )
        config = {
            "limit": 10,
            "chunk_sizes": [256, 512, 1024],
            "queries": metrics["queries"],
            "label_file": str(RETRIEVAL_LABELS),
        }
        return config, metrics
    if name == "retrieval":
        retrieval_queries = load_queries(RETRIEVAL_LABELS)
        metrics = score_retrieval(
            session,
            retrieval_queries,
            api_key=api_key,
            embedding_model=embedding_model,
        )
        config = {
            "k": 10,
            "queries": metrics["queries"],
            "label_file": str(RETRIEVAL_LABELS),
        }
        return config, metrics
    raise ValueError(f"Unknown eval: {name}")
