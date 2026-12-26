"""Shared article identity and storage for every collector."""

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Article, Source


@dataclass(frozen=True)
class ParsedArticle:
    url: str
    title: str
    summary: str | None
    body: str | None
    published_at: datetime
    content_hash: str
    raw: dict


@dataclass
class StoreStats:
    inserted: int = 0
    updated: int = 0
    skipped: int = 0


def content_hash(title: str, summary: str | None, body: str | None) -> str:
    payload = "\n".join([title, summary or "", body or ""])
    return hashlib.sha256(payload.encode()).hexdigest()


def canonical_url(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def classify_existing(existing_hash: str | None, new_hash: str) -> str:
    """Decide what a repeat collect should do with a URL we may already have."""
    if existing_hash is None:
        return "insert"
    if existing_hash == new_hash:
        return "skip"
    return "update"


def get_or_create_source(session: Session, *, name: str, domain: str, type: str) -> Source:
    source = session.scalar(select(Source).where(Source.domain == domain))
    if source is None:
        source = Source(name=name, domain=domain, type=type)
        session.add(source)
        session.flush()
    return source


def store_articles(
    session: Session,
    source_id: int,
    articles: list[ParsedArticle],
    *,
    fetched_at: datetime | None = None,
) -> StoreStats:
    fetched_at = fetched_at or datetime.now(timezone.utc)
    stats = StoreStats()
    for article in articles:
        existing = session.scalar(select(Article).where(Article.url == article.url))
        action = classify_existing(
            None if existing is None else existing.content_hash,
            article.content_hash,
        )
        if action == "insert":
            session.add(
                Article(
                    source_id=source_id,
                    url=article.url,
                    title=article.title,
                    summary=article.summary,
                    body=article.body,
                    published_at=article.published_at,
                    fetched_at=fetched_at,
                    content_hash=article.content_hash,
                    raw_json=article.raw,
                )
            )
            session.flush()
            stats.inserted += 1
        elif action == "update" and existing is not None:
            existing.title = article.title
            existing.summary = article.summary
            existing.body = article.body
            existing.published_at = article.published_at
            existing.fetched_at = fetched_at
            existing.content_hash = article.content_hash
            existing.raw_json = article.raw
            stats.updated += 1
        else:
            stats.skipped += 1
    return stats
