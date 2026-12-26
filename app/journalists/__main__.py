"""Load journalist rows from stored Guardian bylines."""

from app.db import SessionLocal
from app.journalists.load import load_journalists


def main() -> None:
    with SessionLocal() as session:
        stats = load_journalists(session)
        session.commit()
    print(
        f"articles={stats.articles} linked={stats.linked} journalists={stats.journalists}"
    )


if __name__ == "__main__":
    main()
