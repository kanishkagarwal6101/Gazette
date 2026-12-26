"""Search stored claims or article chunks and print the hits."""

import argparse
from datetime import datetime, timezone

from app.config import settings
from app.db import SessionLocal
from app.retrieval.chunks import retrieve_chunks
from app.retrieval.claims import retrieve_claims


def parse_as_of(value: str) -> datetime:
    """Read an ISO date or datetime. A date alone means the end of that UTC day."""
    if len(value) == 10:
        day = datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
        return day.replace(hour=23, minute=59, second=59, microsecond=999999)
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def main() -> None:
    parser = argparse.ArgumentParser(description="Hybrid retrieval with an as-of clock")
    parser.add_argument("--query", required=True, help="Question or keywords to search")
    parser.add_argument("--as-of", default="", help="ISO date or datetime; default is now")
    parser.add_argument("--limit", type=int, default=10, help="How many rows to return")
    parser.add_argument("--path", choices=("claims", "chunks"), default="claims")
    parser.add_argument("--version", default="extract-v2", help="extraction_version to search")
    args = parser.parse_args()

    as_of = parse_as_of(args.as_of) if args.as_of else None
    clock = args.as_of or "now"
    with SessionLocal() as session:
        if args.path == "chunks":
            hits = retrieve_chunks(
                session,
                args.query,
                as_of=as_of,
                api_key=settings.openai_api_key,
                embedding_model=settings.embedding_model,
                limit=args.limit,
            )
            print(f"path=chunks query={args.query!r} as_of={clock} hits={len(hits)}")
            for hit in hits:
                preview = " ".join(hit.text.split())[:180]
                print(
                    f"{hit.id} article={hit.article_id} chunk={hit.chunk_index} "
                    f"{hit.published_at.isoformat()} "
                    f"kw={hit.keyword_rank} vec={hit.vector_rank} score={hit.score:.4f}"
                )
                print(f"  {preview}")
            return

        hits = retrieve_claims(
            session,
            args.query,
            as_of=as_of,
            api_key=settings.openai_api_key,
            embedding_model=settings.embedding_model,
            extraction_version=args.version,
            limit=args.limit,
        )

    print(f"path=claims query={args.query!r} as_of={clock} hits={len(hits)}")
    for hit in hits:
        print(
            f"{hit.id} {hit.published_at.isoformat()} {hit.stage} "
            f"{hit.player_name} -> {hit.to_club_name} "
            f"kw={hit.keyword_rank} vec={hit.vector_rank} score={hit.score:.4f}"
        )
        print(f"  {hit.claim_text}")


if __name__ == "__main__":
    main()
