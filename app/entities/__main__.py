"""Resolve extracted names on one extraction version and print the counts."""

import argparse
import json
from pathlib import Path

from app.db import SessionLocal
from app.entities.resolve import resolve_claims

UNMATCHED_PATH = Path("logs/unmatched-entities.jsonl")


def main() -> None:
    parser = argparse.ArgumentParser(description="Resolve player and club names to Wikidata ids")
    parser.add_argument("--version", default="extract-v2", help="extraction_version to resolve")
    parser.add_argument("--pause", type=float, default=1.0, help="Seconds between Wikidata calls")
    args = parser.parse_args()

    skip_unmatched: set[tuple[str, str]] = set()
    if UNMATCHED_PATH.exists():
        for line in UNMATCHED_PATH.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                skip_unmatched.add((row["kind"], row["name"]))

    with SessionLocal() as session:
        stats = resolve_claims(
            session,
            extraction_version=args.version,
            pause_seconds=args.pause,
            skip_unmatched=skip_unmatched,
        )
        session.commit()

    UNMATCHED_PATH.parent.mkdir(exist_ok=True)
    UNMATCHED_PATH.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in stats.unmatched)
    )
    print(
        f"claims={stats.claims} "
        f"players={stats.players_resolved}/{stats.claims} "
        f"to_clubs={stats.to_clubs_resolved}/{stats.claims} "
        f"from_clubs={stats.from_clubs_resolved}/{stats.from_clubs_present} "
        f"unmatched={len(stats.unmatched)}"
    )


if __name__ == "__main__":
    main()
