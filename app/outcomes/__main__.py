"""Load completed transfers from Wikipedia and resolve the names."""

import argparse
import json
from pathlib import Path

from app.db import SessionLocal
from app.outcomes.load import load_window
from app.outcomes.wikipedia import (
    SUMMER_2026_PAGE,
    WINTER_2026_PAGE,
    fetch_wikitext,
    parse_summer_2026,
    parse_winter_2026,
)

UNMATCHED_PATH = Path("logs/unmatched-outcomes.jsonl")
WINDOWS = {
    "summer": {
        "page": SUMMER_2026_PAGE,
        "cache": Path("logs/wikipedia-summer-2026.wikitext"),
        "parse": parse_summer_2026,
    },
    "winter": {
        "page": WINTER_2026_PAGE,
        "cache": Path("logs/wikipedia-winter-2026.wikitext"),
        "parse": parse_winter_2026,
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Load ground-truth transfers for a closed window")
    parser.add_argument(
        "--window",
        choices=sorted(WINDOWS),
        default="summer",
        help="Which Wikipedia list to load",
    )
    parser.add_argument("--pause", type=float, default=1.0, help="Seconds between Wikidata calls")
    parser.add_argument(
        "--skip-resolve",
        action="store_true",
        help="Store Wikipedia names without looking up Wikidata ids",
    )
    parser.add_argument(
        "--from-file",
        default="",
        help="Read cached Wikipedia wikitext instead of fetching the page",
    )
    parser.add_argument(
        "--max-lookups",
        type=int,
        default=0,
        help="Stop after this many Wikidata lookups; 0 means no limit",
    )
    args = parser.parse_args()
    window = WINDOWS[args.window]

    skip_unmatched: set[tuple[str, str]] = set()
    if UNMATCHED_PATH.exists():
        for line in UNMATCHED_PATH.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                skip_unmatched.add((row["kind"], row["name"]))

    cache_path: Path = window["cache"]
    if args.from_file:
        wikitext = Path(args.from_file).read_text()
    elif cache_path.exists():
        wikitext = cache_path.read_text()
    else:
        wikitext = fetch_wikitext(window["page"])
        cache_path.parent.mkdir(exist_ok=True)
        cache_path.write_text(wikitext)
    parsed = window["parse"](wikitext)
    print(
        f"window={parsed.name} parsed={len(parsed.outcomes)} "
        f"loans={sum(1 for row in parsed.outcomes if row.is_loan)} "
        f"opens_at={parsed.opens_at.isoformat()} "
        f"closes_at={parsed.closes_at.isoformat()}"
    )
    with SessionLocal() as session:
        stats = load_window(
            session,
            parsed,
            pause_seconds=args.pause,
            resolve=not args.skip_resolve,
            max_lookups=args.max_lookups or None,
            skip_unmatched=skip_unmatched,
        )

    unmatched = [
        {"kind": kind, "name": name}
        for kind, name in sorted(skip_unmatched | {(row["kind"], row["name"]) for row in stats.unmatched})
    ]
    UNMATCHED_PATH.parent.mkdir(exist_ok=True)
    UNMATCHED_PATH.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in unmatched)
    )
    print(
        f"outcomes={stats.outcomes} inserted={stats.inserted} updated={stats.updated} "
        f"players={stats.players_resolved}/{stats.outcomes} "
        f"to_clubs={stats.to_clubs_resolved}/{stats.outcomes} "
        f"unmatched={len(unmatched)} lookups={stats.lookups}"
    )


if __name__ == "__main__":
    main()
