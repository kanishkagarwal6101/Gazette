"""Keep retrieval inside the requested clock time.

The cut belongs in SQL, not in Python after the rows come back.
"""

from datetime import datetime, timezone


def resolve_as_of(as_of: datetime | None) -> datetime:
    """Return the clock time to filter on.

    If the caller passes no as_of, the clock is now.
    A missing as_of does not mean "no filter".
    """
    if as_of is None:
        return datetime.now(timezone.utc)

    if as_of.tzinfo is None:
        return as_of.replace(tzinfo=timezone.utc)

    return as_of


def as_of_sql() -> str:
    """Return the SQL condition that keeps only rows published by :as_of.

    Use this inside WHERE. Both keyword search and vector search must
    include it. The bound parameter name is as_of.
    """
    return "published_at <= :as_of"
