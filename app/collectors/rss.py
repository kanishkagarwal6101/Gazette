"""RSS collectors store headlines and summaries. They do not fetch article pages.

BBC Sport's gossip feed is the daily rumour round-up, so every item is kept.
Sky Sports and talkSPORT publish general football feeds, so only titles that
look like transfer news are stored.
"""

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import timezone
from email.utils import parsedate_to_datetime

import httpx
from sqlalchemy.orm import Session

from app.collectors.common import (
    ParsedArticle,
    StoreStats,
    canonical_url,
    content_hash,
    get_or_create_source,
    store_articles,
)

SUMMARY_LIMIT = 2000
USER_AGENT = "Gazette/0.1 (personal transfer-rumour research)"
TRANSFER_TITLE = re.compile(
    r"^(papers:)|\b(gossip|transfer|transfers|rumour|rumor|bid|signing|signings|target|talks|fee|linked|interest)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Feed:
    name: str
    domain: str
    url: str
    title_pattern: re.Pattern[str] | None


FEEDS = [
    Feed(
        name="BBC Sport",
        domain="bbc.co.uk",
        url="https://feeds.bbci.co.uk/sport/football/gossip/rss.xml",
        title_pattern=None,
    ),
    Feed(
        name="Sky Sports",
        domain="skysports.com",
        url="https://www.skysports.com/rss/11661",
        title_pattern=TRANSFER_TITLE,
    ),
    Feed(
        name="talkSPORT",
        domain="talksport.com",
        url="https://talksport.com/football/feed/",
        title_pattern=TRANSFER_TITLE,
    ),
]


def plain_text(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s+([.,;:!?])", r"\1", text)


def keep_title(title: str, pattern: re.Pattern[str] | None) -> bool:
    if pattern is None:
        return True
    return pattern.search(title) is not None


def parse_feed(xml_bytes: bytes, *, title_pattern: re.Pattern[str] | None) -> list[ParsedArticle]:
    root = ET.fromstring(xml_bytes)
    articles: list[ParsedArticle] = []
    for item in root.findall("./channel/item"):
        title = plain_text(item.findtext("title") or "")
        link = plain_text(item.findtext("link") or "")
        published_raw = (item.findtext("pubDate") or "").strip()
        if not title or not link or not published_raw or not keep_title(title, title_pattern):
            continue
        published_at = parsedate_to_datetime(published_raw)
        if published_at is None:
            continue
        if published_at.tzinfo is None:
            published_at = published_at.replace(tzinfo=timezone.utc)
        summary = plain_text(item.findtext("description") or "") or None
        if summary and len(summary) > SUMMARY_LIMIT:
            summary = summary[:SUMMARY_LIMIT].rsplit(" ", 1)[0]
        articles.append(
            ParsedArticle(
                url=canonical_url(link),
                title=title,
                summary=summary,
                body=None,
                published_at=published_at,
                content_hash=content_hash(title, summary, None),
                raw={
                    "title": title,
                    "link": link,
                    "description": summary,
                    "pubDate": published_raw,
                },
            )
        )
    return articles


def fetch_feed(url: str) -> bytes:
    response = httpx.get(url, timeout=30, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    response.raise_for_status()
    return response.content


def collect_feed(session: Session, feed: Feed) -> StoreStats:
    parsed = parse_feed(fetch_feed(feed.url), title_pattern=feed.title_pattern)
    source = get_or_create_source(session, name=feed.name, domain=feed.domain, type="rss")
    return store_articles(session, source.id, parsed)
