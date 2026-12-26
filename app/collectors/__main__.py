"""Run every collector once. The daily cron calls this module."""

from app.collectors import guardian, rss
from app.config import settings
from app.db import SessionLocal
from app.dedupe.run import dedupe_articles


def _safe_message(exc: Exception) -> str:
    text = str(exc)
    if "api-key" in text or "api_key" in text:
        return exc.__class__.__name__
    return text


def run_all() -> int:
    failures = 0
    with SessionLocal() as session:
        try:
            stats = guardian.collect(session, settings.guardian_api_key)
            session.commit()
            print(
                f"Guardian: inserted={stats.inserted} "
                f"updated={stats.updated} skipped={stats.skipped}"
            )
        except Exception as exc:
            session.rollback()
            failures += 1
            print(f"Guardian: failed ({_safe_message(exc)})")

        for feed in rss.FEEDS:
            try:
                stats = rss.collect_feed(session, feed)
                session.commit()
                print(
                    f"{feed.name}: inserted={stats.inserted} "
                    f"updated={stats.updated} skipped={stats.skipped}"
                )
            except Exception as exc:
                session.rollback()
                failures += 1
                print(f"{feed.name}: failed ({_safe_message(exc)})")

        try:
            stats = dedupe_articles(session)
            session.commit()
            print(f"Dedupe: articles={stats.articles} duplicates={stats.duplicates}")
        except Exception as exc:
            session.rollback()
            failures += 1
            print(f"Dedupe: failed ({_safe_message(exc)})")
    return failures


def main() -> None:
    raise SystemExit(run_all())


if __name__ == "__main__":
    main()
