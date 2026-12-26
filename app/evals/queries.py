"""Load labelled eval queries."""

import json
from datetime import datetime, timezone
from pathlib import Path

LABELS = Path("labels/abstention.jsonl")
RETRIEVAL_LABELS = Path("labels/retrieval.jsonl")


def parse_as_of(value: str) -> datetime:
    if len(value) == 10:
        day = datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
        return day.replace(hour=23, minute=59, second=59, microsecond=999999)
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def load_queries(path: Path = LABELS) -> list[dict]:
    rows: list[dict] = []
    for line in path.read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows
