"""Compare claim retrieval and chunk retrieval on the same questions."""

from sqlalchemy.orm import Session

from app.evals.queries import parse_as_of
from app.index.embed import embed_texts
from app.retrieval.chunks import retrieve_chunks
from app.retrieval.claims import retrieve_claims

CHUNK_SIZES = (256, 512, 1024)


def _norm(value: str) -> str:
    return (
        value.casefold()
        .replace("ã", "a")
        .replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
    )


def _contains(haystack: str, needle: str) -> bool:
    return _norm(needle) in _norm(haystack)


def _needles(query: dict) -> tuple[str | None, str | None]:
    player = query.get("player") or query.get("expected_player")
    club = query.get("club") or query.get("expected_club")
    player_needle = player.split()[-1] if player else None
    club_needle = club.split()[-1] if club else None
    return player_needle, club_needle


def score_paths(
    session: Session,
    queries: list[dict],
    *,
    api_key: str,
    embedding_model: str,
    limit: int = 10,
    sizes: tuple[int, ...] = CHUNK_SIZES,
) -> dict:
    usable = [
        query
        for query in queries
        if not query.get("should_abstain")
        and (query.get("player") or query.get("expected_player") or query.get("club") or query.get("expected_club"))
    ]
    claim_hits = 0
    claim_rows = []
    vectors = embed_texts(
        [query["question"] for query in usable],
        api_key=api_key,
        embedding_model=embedding_model,
    ) if usable else []
    query_vectors = {
        query["id"]: vector for query, vector in zip(usable, vectors, strict=True)
    }
    for query in usable:
        clock = parse_as_of(query["as_of"])
        claims = retrieve_claims(
            session,
            query["question"],
            as_of=clock,
            api_key=api_key,
            embedding_model=embedding_model,
            query_vector=query_vectors[query["id"]],
            limit=limit,
        )
        relevant = set(query.get("relevant_claim_ids") or [])
        player_needle, club_needle = _needles(query)
        if relevant:
            claim_hit = bool(relevant & {claim.id for claim in claims})
        else:
            claim_hit = any(
                (player_needle is None or _contains(claim.player_name, player_needle))
                and (club_needle is None or _contains(claim.to_club_name, club_needle))
                for claim in claims
            )
        claim_hits += int(claim_hit)
        claim_rows.append({"id": query["id"], "claim_hit": claim_hit})

    size_scores = []
    for size in sizes:
        chunk_hits = 0
        rows = []
        for query in usable:
            clock = parse_as_of(query["as_of"])
            chunks = retrieve_chunks(
                session,
                query["question"],
                as_of=clock,
                api_key=api_key,
                embedding_model=embedding_model,
                query_vector=query_vectors[query["id"]],
                limit=limit,
                size=size,
            )
            player_needle, club_needle = _needles(query)
            chunk_hit = any(
                (player_needle is None or _contains(chunk.text, player_needle))
                and (club_needle is None or _contains(chunk.text, club_needle))
                for chunk in chunks
            )
            chunk_hits += int(chunk_hit)
            rows.append({"id": query["id"], "chunk_hit": chunk_hit})
        total = len(usable)
        size_scores.append(
            {
                "chunk_size": size,
                "chunk_hit_at_10": round(chunk_hits / total, 4) if total else 0.0,
                "rows": rows,
            }
        )

    total = len(usable)
    return {
        "queries": total,
        "limit": limit,
        "claim_hit_at_10": round(claim_hits / total, 4) if total else 0.0,
        "sizes": size_scores,
        "claim_rows": claim_rows,
    }
