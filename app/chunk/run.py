"""Write chunks for original articles that do not have any yet.

Syndicated copies stay unchunked, the same way they produce no claims.
"""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.chunk.split import DEFAULT_OVERLAP, DEFAULT_SIZE, article_text, chunk_text
from app.models import Article, ArticleChunk


def chunk_articles(
    session: Session,
    *,
    size: int = DEFAULT_SIZE,
    overlap: int = DEFAULT_OVERLAP,
    rebuild: bool = False,
) -> int:
    if rebuild:
        session.execute(delete(ArticleChunk).where(ArticleChunk.size == size))
        session.flush()

    chunked_ids = set(
        session.scalars(
            select(ArticleChunk.article_id).where(ArticleChunk.size == size).distinct()
        )
    )
    articles = list(
        session.scalars(
            select(Article)
            .where(Article.duplicate_of.is_(None))
            .order_by(Article.id)
        )
    )
    written = 0
    for article in articles:
        if article.id in chunked_ids:
            continue
        pieces = chunk_text(
            article_text(title=article.title, summary=article.summary, body=article.body),
            size=size,
            overlap=overlap,
        )
        for piece in pieces:
            session.add(
                ArticleChunk(
                    article_id=article.id,
                    size=size,
                    chunk_index=piece.index,
                    text=piece.text,
                    token_count=piece.token_count,
                    published_at=article.published_at,
                )
            )
        written += len(pieces)
    return written
