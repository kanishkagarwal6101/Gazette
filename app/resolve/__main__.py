"""Resolve extract-v2 bid and agreed claims against ground truth."""

import argparse

from app.db import SessionLocal
from app.resolve.claims import resolve_claims


def main() -> None:
    parser = argparse.ArgumentParser(description="Resolve scored claims against completed transfers")
    parser.add_argument("--version", default="extract-v2", help="extraction_version to resolve")
    args = parser.parse_args()

    with SessionLocal() as session:
        stats = resolve_claims(session, extraction_version=args.version)
        session.commit()
    print(
        f"resolved={stats.claims} true={stats.true} false={stats.false} "
        f"pending={stats.pending} skipped={stats.skipped} version={args.version}"
    )


if __name__ == "__main__":
    main()
