"""Chunk original articles, then embed any chunk that still has no vector."""

import argparse

from app.chunk.run import chunk_articles
from app.chunk.split import DEFAULT_OVERLAP, DEFAULT_SIZE
from app.config import settings
from app.db import SessionLocal
from app.index.chunks import index_chunks


def main() -> None:
    parser = argparse.ArgumentParser(description="Chunk articles and embed the chunks")
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE, help="Tokens per chunk")
    parser.add_argument("--overlap", type=int, default=DEFAULT_OVERLAP, help="Tokens shared by neighbours")
    parser.add_argument("--rebuild", action="store_true", help="Delete existing chunks and split again")
    args = parser.parse_args()

    with SessionLocal() as session:
        written = chunk_articles(
            session,
            size=args.size,
            overlap=args.overlap,
            rebuild=args.rebuild,
        )
        session.commit()
        print(f"chunks={written} size={args.size} overlap={args.overlap}")
        embedded = index_chunks(
            session,
            api_key=settings.openai_api_key,
            embedding_model=settings.embedding_model,
        )
    print(f"embedded={embedded}")


if __name__ == "__main__":
    main()
