from datetime import datetime, timezone

import pytest
from sqlalchemy import select, text

from app.collectors.guardian import (
    GuardianPage,
    classify_existing,
    collect_range,
    content_hash,
    parse_result,
    search_transfer_page,
    store_articles,
    canonical_url,
    get_or_create_guardian_source,
)
from app.db import SessionLocal
from app.models import Article

ITEM = {
    "webTitle": "United agree fee for a midfielder",
    "webUrl": "https://www.theguardian.com/football/2026/dec/12/united-fee?CMP=share",
    "webPublicationDate": "2026-12-12T06:00:33Z",
    "fields": {
        "trailText": "A short summary",
        "bodyText": "<p>Talks are advanced.</p>",
        "byline": "Jane Doe",
    },
}


def test_canonical_url_drops_tracking_query() -> None:
    assert (
        canonical_url(ITEM["webUrl"])
        == "https://www.theguardian.com/football/2026/dec/12/united-fee"
    )


def test_parse_result_uses_fields_and_stable_hash() -> None:
    parsed = parse_result(ITEM)

    assert parsed.title == "United agree fee for a midfielder"
    assert parsed.summary == "A short summary"
    assert parsed.body == "<p>Talks are advanced.</p>"
    assert parsed.published_at == datetime(2026, 12, 12, 6, 0, 33, tzinfo=timezone.utc)
    assert parsed.content_hash == content_hash(parsed.title, parsed.summary, parsed.body)


def test_classify_existing_is_idempotent() -> None:
    assert classify_existing(None, "abc") == "insert"
    assert classify_existing("abc", "abc") == "skip"
    assert classify_existing("abc", "def") == "update"


@pytest.fixture
def session():
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
    except Exception as exc:
        pytest.skip(f"Postgres is not available: {exc}")
    try:
        yield db
    finally:
        db.rollback()
        db.close()


def test_store_articles_skips_unchanged_url(session) -> None:
    source = get_or_create_guardian_source(session)
    parsed = parse_result(ITEM)
    parsed = parsed.__class__(
        **{**parsed.__dict__, "url": "https://example.com/gazette-idempotency-test"}
    )

    first = store_articles(session, source.id, [parsed])
    second = store_articles(session, source.id, [parsed])

    assert first.inserted == 1
    assert second.skipped == 1
    stored = session.scalar(select(Article).where(Article.url == parsed.url))
    assert stored is not None
    assert stored.content_hash == parsed.content_hash


class _Response:
    def __init__(self, body: dict) -> None:
        self._body = body

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._body


def test_daily_search_asks_for_the_newest_page(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict = {}

    def fake_get(url: str, *, params: dict, timeout: int, headers: dict) -> _Response:
        captured["url"] = url
        captured["params"] = params
        return _Response(
            {"response": {"status": "ok", "results": [], "currentPage": 1, "pages": 1}}
        )

    monkeypatch.setattr("app.collectors.guardian.httpx.get", fake_get)
    page = search_transfer_page("test-key")

    assert page.pages == 1
    assert captured["params"]["order-by"] == "newest"
    assert captured["params"]["page-size"] == 10
    assert "from-date" not in captured["params"]
    assert "to-date" not in captured["params"]


def test_range_search_sends_inclusive_dates(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict = {}

    def fake_get(url: str, *, params: dict, timeout: int, headers: dict) -> _Response:
        captured["params"] = params
        return _Response(
            {"response": {"status": "ok", "results": [], "currentPage": 3, "pages": 8}}
        )

    monkeypatch.setattr("app.collectors.guardian.httpx.get", fake_get)
    page = search_transfer_page(
        "test-key",
        page_size=50,
        page=3,
        from_date="2026-06-01",
        to_date="2026-09-01",
    )

    assert page.page == 3
    assert page.pages == 8
    assert captured["params"]["from-date"] == "2026-06-01"
    assert captured["params"]["to-date"] == "2026-09-01"
    assert captured["params"]["order-by"] == "oldest"
    assert captured["params"]["page"] == 3


def test_collect_range_walks_every_page(session, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []

    def fake_search(api_key: str, *, page_size: int, page: int, from_date: str, to_date: str) -> GuardianPage:
        calls.append(page)
        item = {
            **ITEM,
            "webUrl": f"https://www.theguardian.com/football/2026/jun/01/range-{page}",
            "webTitle": f"Range page {page}",
        }
        return GuardianPage(results=[item], page=page, pages=2)

    monkeypatch.setattr("app.collectors.guardian.search_transfer_page", fake_search)
    stats = collect_range(
        session,
        "test-key",
        from_date="2026-06-01",
        to_date="2026-09-01",
        page_size=50,
        pause_seconds=0,
    )

    assert calls == [1, 2]
    assert stats.inserted == 2
