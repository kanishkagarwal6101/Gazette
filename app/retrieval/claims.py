"""Hybrid search over stored claims.

Keyword search uses `claims.tsv`. Vector search uses `claims.embedding`.
The two ranked lists are merged with Reciprocal Rank Fusion.
Both searches apply the as-of cut in SQL.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.index.embed import embed_texts
from app.index.vector import EMBEDDING_DIM
from app.retrieval.as_of import as_of_sql, resolve_as_of
from app.retrieval.rrf import reciprocal_rank_fusion

DEFAULT_VERSION = "extract-v2"
DEFAULT_LIMIT = 10
DEFAULT_CANDIDATES = 50

# plainto_tsquery ANDs every term, so a normal question often matches nothing.
# OR the terms, then let ts_rank_cd prefer claims that match more of them.
KEYWORD_TSQUERY = """
replace(nullif(plainto_tsquery('english', :query)::text, ''), '&', '|')::tsquery
"""


@dataclass(frozen=True)
class RetrievedClaim:
    """One claim that survived the as-of cut, with its fused rank."""

    id: int
    article_id: int
    player_name: str
    from_club_name: str | None
    to_club_name: str
    stage: str
    claim_text: str
    published_at: datetime
    score: float
    keyword_rank: int | None
    vector_rank: int | None


def keyword_search(
    session: Session,
    query: str,
    *,
    as_of: datetime | None = None,
    extraction_version: str = DEFAULT_VERSION,
    limit: int = DEFAULT_CANDIDATES,
) -> list[int]:
    """Return claim ids whose text matches the query, best first."""
    clock = resolve_as_of(as_of)
    if not query.strip() or limit <= 0:
        return []

    rows = session.execute(
        text(
            f"""
            SELECT id
            FROM claims
            WHERE extraction_version = :version
              AND embedding IS NOT NULL
              AND {as_of_sql()}
              AND tsv @@ {KEYWORD_TSQUERY}
            ORDER BY ts_rank_cd(tsv, {KEYWORD_TSQUERY}) DESC,
                     published_at DESC,
                     id
            LIMIT :limit
            """
        ),
        {
            "version": extraction_version,
            "as_of": clock,
            "query": query,
            "limit": limit,
        },
    )
    return [row.id for row in rows]


def vector_search(
    session: Session,
    query_vector: list[float],
    *,
    as_of: datetime | None = None,
    extraction_version: str = DEFAULT_VERSION,
    limit: int = DEFAULT_CANDIDATES,
) -> list[int]:
    """Return claim ids nearest the query vector, closest first."""
    clock = resolve_as_of(as_of)
    if limit <= 0:
        return []
    if len(query_vector) != EMBEDDING_DIM:
        raise ValueError(f"Expected {EMBEDDING_DIM} dimensions, got {len(query_vector)}")

    rows = session.execute(
        text(
            f"""
            SELECT id
            FROM claims
            WHERE extraction_version = :version
              AND embedding IS NOT NULL
              AND {as_of_sql()}
            ORDER BY embedding <=> CAST(:query_embedding AS vector),
                     published_at DESC,
                     id
            LIMIT :limit
            """
        ),
        {
            "version": extraction_version,
            "as_of": clock,
            "query_embedding": _vector_literal(query_vector),
            "limit": limit,
        },
    )
    return [row.id for row in rows]


def retrieve_claims(
    session: Session,
    query: str,
    *,
    as_of: datetime | None = None,
    api_key: str = "",
    embedding_model: str = "",
    query_vector: list[float] | None = None,
    extraction_version: str = DEFAULT_VERSION,
    limit: int = DEFAULT_LIMIT,
    candidate_limit: int = DEFAULT_CANDIDATES,
) -> list[RetrievedClaim]:
    """Search claims with keywords and vectors, then fuse the two lists."""
    clock = resolve_as_of(as_of)
    if not query.strip() or limit <= 0:
        return []

    vector = query_vector
    if vector is None:
        vector = embed_texts(
            [query],
            api_key=api_key,
            embedding_model=embedding_model,
        )[0]

    keyword_ids = keyword_search(
        session,
        query,
        as_of=clock,
        extraction_version=extraction_version,
        limit=candidate_limit,
    )
    vector_ids = vector_search(
        session,
        vector,
        as_of=clock,
        extraction_version=extraction_version,
        limit=candidate_limit,
    )
    fused = reciprocal_rank_fusion([keyword_ids, vector_ids])[:limit]
    if not fused:
        return []

    keyword_rank = {claim_id: rank for rank, claim_id in enumerate(keyword_ids, start=1)}
    vector_rank = {claim_id: rank for rank, claim_id in enumerate(vector_ids, start=1)}
    claims = _load_claims(
        session,
        [claim_id for claim_id, _score in fused],
        as_of=clock,
        extraction_version=extraction_version,
    )
    results: list[RetrievedClaim] = []
    for claim_id, score in fused:
        claim = claims.get(claim_id)
        if claim is None:
            continue
        results.append(
            RetrievedClaim(
                id=claim.id,
                article_id=claim.article_id,
                player_name=claim.player_name,
                from_club_name=claim.from_club_name,
                to_club_name=claim.to_club_name,
                stage=claim.stage,
                claim_text=claim.claim_text,
                published_at=claim.published_at,
                score=score,
                keyword_rank=keyword_rank.get(claim_id),
                vector_rank=vector_rank.get(claim_id),
            )
        )
    return results


def _load_claims(
    session: Session,
    claim_ids: list[int],
    *,
    as_of: datetime,
    extraction_version: str,
) -> dict[int, object]:
    rows = session.execute(
        text(
            f"""
            SELECT id, article_id, player_name, from_club_name, to_club_name,
                   stage, claim_text, published_at
            FROM claims
            WHERE id IN :claim_ids
              AND extraction_version = :version
              AND {as_of_sql()}
            """
        ).bindparams(bindparam("claim_ids", expanding=True)),
        {
            "claim_ids": claim_ids,
            "version": extraction_version,
            "as_of": as_of,
        },
    )
    return {row.id: row for row in rows}


def _vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(str(float(item)) for item in vector) + "]"
