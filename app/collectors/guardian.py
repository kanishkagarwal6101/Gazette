"""Fetch Guardian football transfer stories and store each URL once.

The daily collect asks for the newest page. A date-range collect pages
through `from-date` and `to-date`, so a closed window can be backfilled.
Running either again skips a story whose text has not changed, and updates
a story whose text has. The byline stays in `raw_json` and is copied onto
journalist rows by `python -m app.journalists`.
"""

import argparse
import time
from dataclasses import dataclass
from datetime import datetime

import httpx
from sqlalchemy.orm import Session

from app.collectors.common import (
    ParsedArticle,
    StoreStats,
    canonical_url,
    classify_existing,
    content_hash,
    get_or_create_source,
    store_articles,
)

SEARCH_URL = "https://content.guardianapis.com/search"
GUARDIAN_NAME = "The Guardian"
GUARDIAN_DOMAIN = "theguardian.com"


def parse_result(item: dict) -> ParsedArticle:
    url = item.get("webUrl")
    title = item.get("webTitle")
    published = item.get("webPublicationDate")
    if not url or not title or not published:
        raise ValueError("Guardian result is missing url, title, or publication date")

    fields = item.get("fields") or {}
    summary = fields.get("trailText") or None
    body = fields.get("bodyText") or None
    return ParsedArticle(
        url=canonical_url(url),
        title=title,
        summary=summary,
        body=body,
        published_at=datetime.fromisoformat(published.replace("Z", "+00:00")),
        content_hash=content_hash(title, summary, body),
        raw=item,
    )


@dataclass(frozen=True)
class GuardianPage:
    results: list[dict]
    page: int
    pages: int


def _iso_date(value: str) -> str:
    datetime.strptime(value, "%Y-%m-%d")
    return value


def search_transfer_page(
    api_key: str,
    *,
    page_size: int = 10,
    page: int = 1,
    from_date: str | None = None,
    to_date: str | None = None,
) -> GuardianPage:
    """One Guardian search call. Developer keys allow about 500 calls a day."""
    if not api_key:
        raise RuntimeError("GUARDIAN_API_KEY is not set")
    if page_size < 1 or page_size > 50:
        raise ValueError("page_size must be between 1 and 50")
    if page < 1:
        raise ValueError("page must be at least 1")

    params: dict[str, str | int] = {
        "api-key": api_key,
        "section": "football",
        "q": "transfer",
        "show-fields": "trailText,bodyText,byline,headline",
        "order-by": "oldest" if from_date or to_date else "newest",
        "page-size": page_size,
        "page": page,
    }
    if from_date:
        params["from-date"] = _iso_date(from_date)
    if to_date:
        params["to-date"] = _iso_date(to_date)

    response = httpx.get(
        SEARCH_URL,
        params=params,
        timeout=30,
        headers={"User-Agent": "Gazette/0.1 (personal transfer-rumour research)"},
    )
    response.raise_for_status()
    payload = response.json()
    body = payload.get("response", {})
    status = body.get("status")
    if status != "ok":
        raise RuntimeError(f"Guardian search status was {status!r}")
    return GuardianPage(
        results=body.get("results") or [],
        page=int(body.get("currentPage") or page),
        pages=int(body.get("pages") or 0),
    )


def fetch_transfer_page(
    api_key: str,
    *,
    page_size: int = 10,
    page: int = 1,
    from_date: str | None = None,
    to_date: str | None = None,
) -> list[dict]:
    return search_transfer_page(
        api_key,
        page_size=page_size,
        page=page,
        from_date=from_date,
        to_date=to_date,
    ).results


def get_or_create_guardian_source(session: Session):
    return get_or_create_source(
        session, name=GUARDIAN_NAME, domain=GUARDIAN_DOMAIN, type="api"
    )


def collect(session: Session, api_key: str, *, page_size: int = 10) -> StoreStats:
    parsed = [parse_result(item) for item in fetch_transfer_page(api_key, page_size=page_size)]
    source = get_or_create_guardian_source(session)
    return store_articles(session, source.id, parsed)


def collect_range(
    session: Session,
    api_key: str,
    *,
    from_date: str,
    to_date: str,
    page_size: int = 50,
    pause_seconds: float = 1.0,
) -> StoreStats:
    """Store every football "transfer" hit published from `from_date` through `to_date`."""
    totals = StoreStats()
    source = get_or_create_guardian_source(session)
    page = 1
    while True:
        found = search_transfer_page(
            api_key,
            page_size=page_size,
            page=page,
            from_date=from_date,
            to_date=to_date,
        )
        parsed: list[ParsedArticle] = []
        for item in found.results:
            try:
                parsed.append(parse_result(item))
            except ValueError:
                totals.skipped += 1
        stats = store_articles(session, source.id, parsed)
        totals.inserted += stats.inserted
        totals.updated += stats.updated
        totals.skipped += stats.skipped
        if page >= found.pages or not found.results:
            break
        page += 1
        if pause_seconds:
            time.sleep(pause_seconds)
    return totals


def main() -> None:
    from app.config import settings
    from app.db import SessionLocal

    parser = argparse.ArgumentParser(description="Collect Guardian transfer stories")
    parser.add_argument("--from-date", help="Backfill start date, YYYY-MM-DD")
    parser.add_argument("--to-date", help="Backfill end date, YYYY-MM-DD, inclusive")
    parser.add_argument("--page-size", type=int, default=50)
    args = parser.parse_args()
    if bool(args.from_date) != bool(args.to_date):
        parser.error("a backfill needs both --from-date and --to-date")

    with SessionLocal() as session:
        if args.from_date and args.to_date:
            stats = collect_range(
                session,
                settings.guardian_api_key,
                from_date=args.from_date,
                to_date=args.to_date,
                page_size=args.page_size,
            )
        else:
            stats = collect(session, settings.guardian_api_key)
        session.commit()
    print(
        f"Guardian: inserted={stats.inserted} "
        f"updated={stats.updated} skipped={stats.skipped}"
    )


if __name__ == "__main__":
    main()
