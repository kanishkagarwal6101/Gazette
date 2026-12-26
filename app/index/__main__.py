"""Embed extract-v2 claims that do not have a vector yet."""

import argparse

from app.config import settings
from app.db import SessionLocal
from app.index.claims import index_claims


def main() -> None:
    parser = argparse.ArgumentParser(description="Embed claims for keyword and vector search")
    parser.add_argument("--version", default="extract-v2", help="extraction_version to index")
    args = parser.parse_args()

    with SessionLocal() as session:
        written = index_claims(
            session,
            api_key=settings.openai_api_key,
            embedding_model=settings.embedding_model,
            extraction_version=args.version,
        )
    print(f"embedded={written} version={args.version}")


if __name__ == "__main__":
    main()
