"""Sign every article and mark near-duplicate copies."""

from app.db import SessionLocal
from app.dedupe.minhash import THRESHOLD
from app.dedupe.run import dedupe_articles
from app.models import Article, Source
from sqlalchemy import select


def main() -> None:
    with SessionLocal() as session:
        stats = dedupe_articles(session)
        session.commit()
        copies = session.execute(
            select(Article.id, Article.duplicate_of, Article.title, Source.name)
            .join(Source, Source.id == Article.source_id)
            .where(Article.duplicate_of.is_not(None))
            .order_by(Article.id)
        ).all()

    print(
        f"articles={stats.articles} duplicates={stats.duplicates} "
        f"pairs={len(stats.pairs)} threshold={THRESHOLD}"
    )
    for article_id, original_id, title, source in copies:
        print(f"copy {article_id} -> {original_id} ({source}) {title}")


if __name__ == "__main__":
    main()
