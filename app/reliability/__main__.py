"""Rebuild source reliability from stored claim resolutions."""

from app.db import SessionLocal
from app.models import Source, SourceReliability
from app.reliability.beta import rebuild, reliability
from sqlalchemy import select


def main() -> None:
    with SessionLocal() as session:
        applied = rebuild(session)
        session.commit()
        rows = list(
            session.scalars(
                select(SourceReliability).order_by(
                    SourceReliability.entity_type, SourceReliability.entity_id
                )
            )
        )
        names = {source.id: source.name for source in session.scalars(select(Source))}

    print(f"applied={applied} rows={len(rows)}")
    for row in rows:
        label = names.get(row.entity_id, str(row.entity_id))
        if row.entity_type != "source":
            label = f"{row.entity_type}:{row.entity_id}"
        score = reliability(row.alpha, row.beta)
        print(
            f"{row.entity_type} {label} alpha={row.alpha} beta={row.beta} "
            f"reliability={score:.4f}"
        )


if __name__ == "__main__":
    main()
