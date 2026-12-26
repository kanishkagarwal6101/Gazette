"""Create journalist rows from stored Guardian bylines and point articles at them."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.extraction.extract import journalist_name
from app.journalists.parse import parse_bylines
from app.models import Article, Journalist


@dataclass
class JournalistStats:
    articles: int = 0
    linked: int = 0
    journalists: int = 0


def load_journalists(session: Session) -> JournalistStats:
    stats = JournalistStats()
    existing = {
        (row.source_id, row.name.casefold()): row
        for row in session.scalars(select(Journalist))
    }
    articles = list(session.scalars(select(Article).order_by(Article.id)))
    stats.articles = len(articles)
    for article in articles:
        names = parse_bylines(journalist_name(article))
        if not names:
            continue
        first: Journalist | None = None
        for name in names:
            key = (article.source_id, name.casefold())
            journalist = existing.get(key)
            if journalist is None:
                journalist = Journalist(
                    name=name,
                    source_id=article.source_id,
                    aliases=[],
                )
                session.add(journalist)
                session.flush()
                existing[key] = journalist
            if first is None:
                first = journalist
        if first is not None and article.journalist_id != first.id:
            article.journalist_id = first.id
            stats.linked += 1
        elif first is not None:
            stats.linked += 1
    stats.journalists = len(existing)
    session.flush()
    return stats
