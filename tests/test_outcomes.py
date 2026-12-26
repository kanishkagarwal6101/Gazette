from datetime import datetime, timezone

import pytest
from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import TransferOutcome, TransferWindow
from app.outcomes.wikipedia import parse_summer_2026, parse_winter_2026

WIKITEXT = """
The '''2026 English football summer transfer window''' ran from 15 June to 23:00 [[British Summer Time|BST]] on 1 September 2026.

== Transfers ==
{| class="wikitable sortable"
!Date
!Player
!Moving from
!Moving to
!Fee
|-
|6 February 2026
|{{flagg|cxx|CIV}} {{sortname|Emmanuel|Agbadou}}
|[[Wolverhampton Wanderers F.C.|Wolverhampton Wanderers]]
|{{flagg|cxx|TUR}} [[Beşiktaş J.K.|Beşiktaş]]
|{{ntsh|1}}Undisclosed {{#invoke:cite|web|url=https://example.test|title=Agbadou|date=6 February 2026}}
|-
| rowspan="2" |9 February 2026
|{{flagg|cxx|CUB}} {{sortname|Onel|Hernández}}
|Unattached
|[[Port Vale F.C.|Port Vale]]
|{{ntsh|0}}Free
|-
|{{sortname|Grant|Ward}}
|Unattached
|[[Port Vale F.C.|Port Vale]]
|{{ntsh|0}}Free
|}

== Loans ==
{| class="wikitable sortable"
!Start date
!End date
!Player
!Moving from
!Moving to
|-
| rowspan="2" |4 February 2026
|30 June 2026
|{{flagg|cxx|LTU}} {{sortname|Tomas|Kalinauskas}}
|[[Burton Albion F.C.|Burton Albion]]
|{{flagg|cxx|NED}} [[Roda JC Kerkrade|Roda JC]]
|-
|30 June 2026
|{{sortname|Seny|Dieng}}
|[[Middlesbrough F.C.|Middlesbrough]]
|[[Sheffield Wednesday F.C.|Sheffield Wednesday]]
|}

== References ==
"""


def test_wikipedia_parser_reads_permanent_moves_and_rowspan_dates() -> None:
    parsed = parse_summer_2026(WIKITEXT)
    permanent = [row for row in parsed.outcomes if not row.is_loan]
    assert [row.player_name for row in permanent] == [
        "Emmanuel Agbadou",
        "Onel Hernández",
        "Grant Ward",
    ]
    assert permanent[0].from_club_name == "Wolverhampton Wanderers"
    assert permanent[0].to_club_name == "Beşiktaş"
    assert permanent[0].fee_text == "Undisclosed"
    assert permanent[1].from_club_name is None
    assert permanent[2].completed_at == datetime(2026, 2, 9, tzinfo=timezone.utc)


def test_wikipedia_parser_reads_loans_and_window_bounds() -> None:
    parsed = parse_summer_2026(WIKITEXT)
    loans = [row for row in parsed.outcomes if row.is_loan]
    assert [row.player_name for row in loans] == ["Tomas Kalinauskas", "Seny Dieng"]
    assert loans[0].to_club_name == "Roda JC"
    assert loans[1].from_club_name == "Middlesbrough"
    assert loans[1].completed_at == datetime(2026, 2, 4, tzinfo=timezone.utc)
    assert loans[0].fee_text == "loan"
    assert parsed.opens_at == datetime(2026, 6, 14, 23, 0, tzinfo=timezone.utc)
    assert parsed.closes_at == datetime(2026, 9, 1, 22, 0, tzinfo=timezone.utc)


WINTER_WIKITEXT = """
The '''2026 English football winter transfer window''' ran from 1 January 2026 to 23:00 [[Greenwich Mean Time|GMT]] on 2 February 2026.

== Transfers ==
{| class="wikitable sortable"
!Date
!Player
!Moving from
!Moving to
!Fee
|-
|5 January 2026
|{{sortname|Example|Player}}
|[[Example Town F.C.|Example Town]]
|[[Sample United F.C.|Sample United]]
|Undisclosed
|}

== Loans ==
{| class="wikitable sortable"
!Start date
!End date
!Player
!Moving from
!Moving to
|}

== References ==
"""


def test_winter_parser_reads_gmt_window_bounds() -> None:
    parsed = parse_winter_2026(WINTER_WIKITEXT)
    assert parsed.name == "2026-winter"
    assert [row.player_name for row in parsed.outcomes] == ["Example Player"]
    assert parsed.opens_at == datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert parsed.closes_at == datetime(2026, 2, 2, 23, 0, tzinfo=timezone.utc)


def test_winter_parser_uses_gmt_when_the_page_omits_the_zone() -> None:
    text = WINTER_WIKITEXT.replace(
        "23:00 [[Greenwich Mean Time|GMT]] on 2 February 2026",
        "2 February 2026",
    )
    parsed = parse_winter_2026(text)
    assert parsed.opens_at == datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert parsed.closes_at == datetime(2026, 2, 2, 23, 0, tzinfo=timezone.utc)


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


def test_loaded_summer_window_has_outcomes(session) -> None:
    window = session.scalar(select(TransferWindow).where(TransferWindow.name == "2026-summer"))
    if window is None:
        pytest.skip("Summer 2026 ground truth is not loaded")
    count = session.scalar(
        select(TransferOutcome.id).where(TransferOutcome.window == "2026-summer").limit(1)
    )
    assert window.closes_at == datetime(2026, 9, 1, 22, 0, tzinfo=timezone.utc)
    assert count is not None
