"""Ask Gazette a question and print the briefing."""

import argparse
from datetime import datetime, timezone

from app.config import settings
from app.db import SessionLocal
from app.synthesis.brief import build_briefing


def parse_as_of(value: str) -> datetime:
    if len(value) == 10:
        day = datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
        return day.replace(hour=23, minute=59, second=59, microsecond=999999)
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def main() -> None:
    parser = argparse.ArgumentParser(description="Answer a transfer question with citations")
    parser.add_argument("--question", required=True)
    parser.add_argument("--as-of", default="")
    parser.add_argument("--no-prose", action="store_true", help="Skip the synthesis model")
    args = parser.parse_args()

    as_of = parse_as_of(args.as_of) if args.as_of else None
    with SessionLocal() as session:
        briefing = build_briefing(
            session,
            args.question,
            as_of=as_of,
            api_key=settings.openai_api_key,
            embedding_model=settings.embedding_model,
            synthesis_model=settings.synthesis_model,
            write_prose=not args.no_prose,
        )

    print(f"as_of={briefing.as_of.isoformat()} abstained={briefing.abstained}")
    if briefing.reason:
        print(f"reason={briefing.reason}")
    print(briefing.briefing)
    for rumour in briefing.rumours:
        print(
            f"{rumour.player} -> {rumour.to_club} "
            f"probability={rumour.probability:.3f} claims={len(rumour.claims)}"
        )
        for citation in rumour.claims:
            print(
                f"  {citation.published_at.date().isoformat()} {citation.stage} "
                f"{citation.source} {citation.url}"
            )


if __name__ == "__main__":
    main()
