"""Read completed transfers from a Wikipedia season list.

The English summer list is a pair of wikitables: permanent moves, then loans.
Club and player names are taken from the wiki markup. Wikidata is used later
to attach canonical ids.
"""

import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html import unescape

import httpx

USER_AGENT = "Gazette/0.1 (personal transfer-rumour research)"
API_URL = "https://en.wikipedia.org/w/api.php"
SUMMER_2026_PAGE = "List of English football transfers summer 2026"
SUMMER_2026_URL = "https://en.wikipedia.org/wiki/List_of_English_football_transfers_summer_2026"
WINDOW_NAME = "2026-summer"
WINTER_2026_PAGE = "List of English football transfers winter 2025–26"
WINTER_2026_URL = "https://en.wikipedia.org/wiki/List_of_English_football_transfers_winter_2025–26"
WINTER_WINDOW_NAME = "2026-winter"
BST = timedelta(hours=1)

_HEADING = re.compile(r"^==\s*(Transfers|Loans|References)\s*==\s*$", re.MULTILINE)
_DATE = re.compile(r"(\d{1,2}\s+[A-Za-z]+\s+\d{4})")
_SORTNAME = re.compile(r"\{\{[Ss]ortname\|([^}|]+)\|([^}|]+)(?:\|[^}]*)?\}\}")
_FLAG = re.compile(r"\{\{[Ff]lag(?:g|icon)?\|[^}]+\}\}")
_LINK = re.compile(r"\[\[([^|\]]+)(?:\|([^\]]+))?\]\]")
_TEMPLATE = re.compile(r"\{\{[^{}]*\}\}")
_CITE = re.compile(r"\{\{#invoke:cite\|.*?\}\}", re.DOTALL)
_ROWSPAN = re.compile(r'rowspan="(\d+)"\s*\|', re.IGNORECASE)
_WINDOW_OPEN = re.compile(
    r"ran from\s+(\d{1,2}\s+[A-Za-z]+(?:\s+\d{4})?)\s+to\s+.*?(\d{1,2}\s+[A-Za-z]+\s+\d{4})",
    re.IGNORECASE | re.DOTALL,
)
_CLOSE_TIME = re.compile(
    r"(\d{1,2}:\d{2})\s+\[\[(?:British Summer Time\|BST|Greenwich Mean Time\|GMT)\]\]",
    re.IGNORECASE,
)
_GMT = re.compile(r"Greenwich Mean Time\|GMT", re.IGNORECASE)


@dataclass(frozen=True)
class ParsedOutcome:
    player_name: str
    from_club_name: str | None
    to_club_name: str
    completed_at: datetime
    fee_text: str | None
    is_loan: bool


@dataclass(frozen=True)
class ParsedWindow:
    name: str
    opens_at: datetime
    closes_at: datetime
    source_url: str
    outcomes: list[ParsedOutcome]


def fetch_wikitext(page: str = SUMMER_2026_PAGE) -> str:
    delay = 5.0
    response: httpx.Response | None = None
    for _attempt in range(6):
        response = httpx.get(
            API_URL,
            params={
                "action": "parse",
                "page": page,
                "prop": "wikitext",
                "format": "json",
            },
            headers={"User-Agent": USER_AGENT},
            timeout=60,
        )
        if response.status_code != 429:
            response.raise_for_status()
            payload = response.json()
            return payload["parse"]["wikitext"]["*"]
        retry_after = response.headers.get("Retry-After")
        wait = float(retry_after) if retry_after and retry_after.isdigit() else delay
        print(f"wikipedia 429, waiting {wait:.0f}s")
        time.sleep(wait)
        delay = min(delay * 2, 60)
    if response is None:
        raise RuntimeError("Wikipedia request failed")
    response.raise_for_status()
    raise RuntimeError("Wikipedia request failed")


def parse_window(wikitext: str, *, name: str, source_url: str) -> ParsedWindow:
    sections = _sections(wikitext)
    outcomes = _parse_table(sections.get("Transfers", ""), is_loan=False)
    outcomes.extend(_parse_table(sections.get("Loans", ""), is_loan=True))
    opens_at, closes_at = _window_bounds(wikitext)
    return ParsedWindow(
        name=name,
        opens_at=opens_at,
        closes_at=closes_at,
        source_url=source_url,
        outcomes=outcomes,
    )


def parse_summer_2026(wikitext: str) -> ParsedWindow:
    return parse_window(wikitext, name=WINDOW_NAME, source_url=SUMMER_2026_URL)


def parse_winter_2026(wikitext: str) -> ParsedWindow:
    return parse_window(wikitext, name=WINTER_WINDOW_NAME, source_url=WINTER_2026_URL)


def _sections(wikitext: str) -> dict[str, str]:
    matches = list(_HEADING.finditer(wikitext))
    found: dict[str, str] = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(wikitext)
        found[match.group(1)] = wikitext[match.end() : end]
    return found


def _window_bounds(wikitext: str) -> tuple[datetime, datetime]:
    match = _WINDOW_OPEN.search(wikitext)
    if match is None:
        raise ValueError("Wikipedia page is missing the window open and close dates")
    close_day = datetime.strptime(match.group(2), "%d %B %Y")
    open_text = match.group(1)
    if re.search(r"\d{4}$", open_text):
        open_day = datetime.strptime(open_text, "%d %B %Y")
    else:
        open_day = datetime.strptime(f"{open_text} {close_day.year}", "%d %B %Y")
        if open_day > close_day:
            open_day = open_day.replace(year=close_day.year - 1)
    close_clock = _CLOSE_TIME.search(wikitext)
    hour, minute = (23, 0)
    if close_clock:
        hour, minute = (int(part) for part in close_clock.group(1).split(":"))
    if _GMT.search(wikitext):
        offset = timedelta(0)
    elif _CLOSE_TIME.search(wikitext) and "BST" in (_CLOSE_TIME.search(wikitext).group(0)):
        offset = BST
    elif close_day.month in {11, 12, 1, 2, 3}:
        # Winter windows close in GMT unless the page names BST.
        offset = timedelta(0)
    else:
        offset = BST
    opens_at = datetime(open_day.year, open_day.month, open_day.day, tzinfo=timezone.utc) - offset
    closes_at = (
        datetime(
            close_day.year,
            close_day.month,
            close_day.day,
            hour,
            minute,
            tzinfo=timezone.utc,
        )
        - offset
    )
    return opens_at, closes_at


def _parse_table(section: str, *, is_loan: bool) -> list[ParsedOutcome]:
    start = section.find("{|")
    end = section.find("|}", start)
    if start < 0 or end < 0:
        return []
    rows = re.split(r"\n\|-", section[start:end])
    outcomes: list[ParsedOutcome] = []
    last_date: datetime | None = None
    date_span = 0
    for raw_row in rows[1:]:
        cells = _cells(raw_row)
        if not cells:
            continue
        if is_loan:
            parsed_row = _loan_row(cells, last_date)
            if parsed_row is None:
                continue
            completed_at, data_cells = parsed_row
            last_date = completed_at
            fee_text = "loan"
        else:
            first_line = _first_cell_line(raw_row)
            parsed_date = _parse_date(cells[0])
            if parsed_date is not None:
                last_date = parsed_date
                span_match = _ROWSPAN.search(first_line)
                date_span = int(span_match.group(1)) - 1 if span_match else 0
                data_cells = cells[1:]
                completed_at = parsed_date
            elif last_date is not None and date_span > 0:
                completed_at = last_date
                date_span -= 1
                data_cells = cells
            else:
                continue
            fee_text = _clean(data_cells[3]) if len(data_cells) > 3 else None

        if len(data_cells) < 3:
            continue
        player_name = _clean(data_cells[0])
        from_club_name = _club_name(_clean(data_cells[1]))
        to_club_name = _clean(data_cells[2])
        if not player_name or not to_club_name:
            continue
        outcomes.append(
            ParsedOutcome(
                player_name=player_name,
                from_club_name=from_club_name,
                to_club_name=to_club_name,
                completed_at=completed_at,
                fee_text=fee_text or None,
                is_loan=is_loan,
            )
        )
    return outcomes


def _loan_row(
    cells: list[str],
    last_date: datetime | None,
) -> tuple[datetime, list[str]] | None:
    """Return the loan start date and the player/from/to cells.

    Wikipedia often rowspans the start date across a day's loans. Those
    continuation rows begin with the end date, which is still a date.
    """
    if len(cells) >= 5 and _parse_date(cells[0]) is not None and _parse_date(cells[1]) is not None:
        return _parse_date(cells[0]), cells[2:]
    if (
        last_date is not None
        and len(cells) >= 4
        and _parse_date(cells[0]) is not None
        and _parse_date(cells[1]) is None
    ):
        return last_date, cells[1:]
    return None


def _first_cell_line(raw_row: str) -> str:
    for line in raw_row.splitlines():
        stripped = line.strip()
        if stripped.startswith("|") and not stripped.startswith("|}") and not stripped.startswith("|+"):
            return stripped
    return ""


def _cells(raw_row: str) -> list[str]:
    cells: list[str] = []
    for line in raw_row.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or stripped.startswith("|}") or stripped.startswith("|+"):
            continue
        body = stripped[1:]
        body = _ROWSPAN.sub("", body, count=1)
        cells.append(body.strip())
    return cells


def _parse_date(value: str) -> datetime | None:
    match = _DATE.search(value)
    if match is None:
        return None
    try:
        day = datetime.strptime(match.group(1), "%d %B %Y")
    except ValueError:
        return None
    return day.replace(tzinfo=timezone.utc)


def _clean(value: str) -> str:
    text = unescape(value)
    text = _CITE.sub("", text)
    text = _FLAG.sub("", text)
    text = _SORTNAME.sub(lambda match: f"{match.group(1)} {match.group(2)}", text)
    text = _LINK.sub(lambda match: match.group(2) or match.group(1), text)
    previous = None
    while previous != text:
        previous = text
        text = _TEMPLATE.sub("", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip(" |")


def _club_name(value: str) -> str | None:
    if not value:
        return None
    if value.casefold() in {"unattached", "free agent", "free agents"}:
        return None
    return value
