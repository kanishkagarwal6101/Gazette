"""Hybrid search over article chunks.

Keyword search uses `article_chunks.tsv`. Vector search uses
`article_chunks.embedding`. The two ranked lists are merged with
Reciprocal Rank Fusion. Both searches apply the as-of cut in SQL.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.index.embed import embed_texts
from app.index.vector import EMBEDDING_DIM
from app.retrieval.as_of import as_of_sql, resolve_as_of
from app.retrieval.claims import KEYWORD_TSQUERY, _vector_literal
from app.retrieval.rrf import reciprocal_rank_fusion

DEFAULT_LIMIT = 10
DEFAULT_CANDIDATES = 50
DEFAULT_SIZE = 512


@dataclass(frozen=True)
class RetrievedChunk:
    """One chunk that survived the as-of cut, with its fused rank."""

    id: int
    article_id: int
    chunk_index: int
    text: str
    published_at: datetime
    score: float
    keyword_rank: int | None
    vector_rank: int | None


def keyword_search(
    session: Session,
    query: str,
    *,
    as_of: datetime | None = None,
    limit: int = DEFAULT_CANDIDATES,
    size: int = DEFAULT_SIZE,
) -> list[int]:
    """Return chunk ids whose text matches the query, best first."""
    clock = resolve_as_of(as_of)
    if not query.strip() or limit <= 0:
        return []

    rows = session.execute(
        text(
            f"""
            SELECT id
            FROM article_chunks
            WHERE embedding IS NOT NULL
              AND size = :size
              AND {as_of_sql()}
              AND tsv @@ {KEYWORD_TSQUERY}
            ORDER BY ts_rank_cd(tsv, {KEYWORD_TSQUERY}) DESC,
                     published_at DESC,
                     id
            LIMIT :limit
            """
        ),
        {"as_of": clock, "query": query, "limit": limit, "size": size},
    )
    return [row.id for row in rows]


def vector_search(
    session: Session,
    query_vector: list[float],
    *,
    as_of: datetime | None = None,
    limit: int = DEFAULT_CANDIDATES,
    size: int = DEFAULT_SIZE,
) -> list[int]:
    """Return chunk ids nearest the query vector, closest first."""
    clock = resolve_as_of(as_of)
    if limit <= 0:
        return []
    if len(query_vector) != EMBEDDING_DIM:
        raise ValueError(f"Expected {EMBEDDING_DIM} dimensions, got {len(query_vector)}")

    rows = session.execute(
        text(
            f"""
            SELECT id
            FROM article_chunks
            WHERE embedding IS NOT NULL
              AND size = :size
              AND {as_of_sql()}
            ORDER BY embedding <=> CAST(:query_embedding AS vector),
                     published_at DESC,
                     id
            LIMIT :limit
            """
        ),
        {
            "as_of": clock,
            "query_embedding": _vector_literal(query_vector),
            "limit": limit,
            "size": size,
        },
    )
    return [row.id for row in rows]


def retrieve_chunks(
    session: Session,
    query: str,
    *,
    as_of: datetime | None = None,
    api_key: str = "",
    embedding_model: str = "",
    query_vector: list[float] | None = None,
    limit: int = DEFAULT_LIMIT,
    candidate_limit: int = DEFAULT_CANDIDATES,
    size: int = DEFAULT_SIZE,
) -> list[RetrievedChunk]:
    """Search chunks with keywords and vectors, then fuse the two lists."""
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
        limit=candidate_limit,
        size=size,
    )
    vector_ids = vector_search(
        session,
        vector,
        as_of=clock,
        limit=candidate_limit,
        size=size,
    )
    fused = reciprocal_rank_fusion([keyword_ids, vector_ids])[:limit]
    if not fused:
        return []

    keyword_rank = {chunk_id: rank for rank, chunk_id in enumerate(keyword_ids, start=1)}
    vector_rank = {chunk_id: rank for rank, chunk_id in enumerate(vector_ids, start=1)}
    chunks = _load_chunks(
        session,
        [chunk_id for chunk_id, _score in fused],
        as_of=clock,
    )
    results: list[RetrievedChunk] = []
    for chunk_id, score in fused:
        chunk = chunks.get(chunk_id)
        if chunk is None:
            continue
        results.append(
            RetrievedChunk(
                id=chunk.id,
                article_id=chunk.article_id,
                chunk_index=chunk.chunk_index,
                text=chunk.text,
                published_at=chunk.published_at,
                score=score,
                keyword_rank=keyword_rank.get(chunk_id),
                vector_rank=vector_rank.get(chunk_id),
            )
        )
    return results


def _load_chunks(
    session: Session,
    chunk_ids: list[int],
    *,
    as_of: datetime,
) -> dict[int, object]:
    rows = session.execute(
        text(
            f"""
            SELECT id, article_id, chunk_index, text, published_at
            FROM article_chunks
            WHERE id IN :chunk_ids
              AND {as_of_sql()}
            """
        ).bindparams(bindparam("chunk_ids", expanding=True)),
        {"chunk_ids": chunk_ids, "as_of": as_of},
    )
    return {row.id: row for row in rows}
