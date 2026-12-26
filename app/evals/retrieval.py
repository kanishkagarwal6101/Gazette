"""Recall@10 and nDCG@10 for labelled claim-retrieval queries."""

import math

from sqlalchemy.orm import Session

from app.evals.queries import parse_as_of
from app.retrieval.claims import retrieve_claims


def recall_at_k(retrieved_ids: list[int], relevant_ids: list[int], k: int = 10) -> float:
    if not relevant_ids:
        return 0.0
    found = set(retrieved_ids[:k]) & set(relevant_ids)
    return len(found) / len(relevant_ids)


def dcg(relevances: list[int]) -> float:
    return sum(rel / math.log2(index + 2) for index, rel in enumerate(relevances))


def ndcg_at_k(retrieved_ids: list[int], relevant_ids: list[int], k: int = 10) -> float:
    relevant = set(relevant_ids)
    gains = [1 if claim_id in relevant else 0 for claim_id in retrieved_ids[:k]]
    ideal = [1] * min(k, len(relevant))
    ideal_dcg = dcg(ideal)
    if ideal_dcg == 0:
        return 0.0
    return dcg(gains) / ideal_dcg


def score_retrieval(
    session: Session,
    queries: list[dict],
    *,
    api_key: str,
    embedding_model: str,
    k: int = 10,
) -> dict:
    rows = []
    recall_sum = 0.0
    ndcg_sum = 0.0
    hits = 0
    for query in queries:
        claims = retrieve_claims(
            session,
            query["question"],
            as_of=parse_as_of(query["as_of"]),
            api_key=api_key,
            embedding_model=embedding_model,
            limit=k,
        )
        retrieved = [claim.id for claim in claims]
        relevant = list(query["relevant_claim_ids"])
        recall = recall_at_k(retrieved, relevant, k)
        ndcg = ndcg_at_k(retrieved, relevant, k)
        hit = bool(set(retrieved) & set(relevant))
        recall_sum += recall
        ndcg_sum += ndcg
        hits += int(hit)
        rows.append(
            {
                "id": query["id"],
                "question": query["question"],
                "as_of": query["as_of"],
                "relevant": len(relevant),
                "retrieved": retrieved,
                "recall_at_10": round(recall, 4),
                "ndcg_at_10": round(ndcg, 4),
                "hit_at_10": hit,
            }
        )
    total = len(queries)
    return {
        "queries": total,
        "k": k,
        "recall_at_10": round(recall_sum / total, 4) if total else 0.0,
        "ndcg_at_10": round(ndcg_sum / total, 4) if total else 0.0,
        "hit_at_10": round(hits / total, 4) if total else 0.0,
        "rows": rows,
    }
