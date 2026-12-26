"""Draft 150 entity + time retrieval queries from stored extract-v2 claims."""

import json
from datetime import timedelta
from pathlib import Path

from sqlalchemy import text

from app.db import SessionLocal

OUT = Path("labels/retrieval.jsonl")
TARGET = 150


def main() -> None:
    rows: list[dict] = []
    with SessionLocal() as session:
        pairs = session.execute(
            text(
                """
                SELECT player_name, to_club_name, max(published_at) AS last_seen, count(*) AS n
                FROM claims
                WHERE extraction_version = 'extract-v2'
                GROUP BY player_name, to_club_name
                ORDER BY n DESC, player_name, to_club_name
                """
            )
        ).all()
        clubs = session.execute(
            text(
                """
                SELECT to_club_name, max(published_at) AS last_seen, count(*) AS n
                FROM claims
                WHERE extraction_version = 'extract-v2'
                GROUP BY to_club_name
                ORDER BY n DESC, to_club_name
                """
            )
        ).all()

        query_id = 1
        for player, club, last_seen, _n in pairs:
            if len(rows) >= 100:
                break
            as_of = (last_seen + timedelta(days=1)).date().isoformat()
            relevant = [
                row.id
                for row in session.execute(
                    text(
                        """
                        SELECT id
                        FROM claims
                        WHERE extraction_version = 'extract-v2'
                          AND player_name = :player
                          AND to_club_name = :club
                          AND published_at <= :as_of
                        ORDER BY id
                        """
                    ),
                    {
                        "player": player,
                        "club": club,
                        "as_of": last_seen + timedelta(days=1),
                    },
                )
            ]
            if not relevant:
                continue
            rows.append(
                {
                    "id": query_id,
                    "question": f"{player} to {club}?",
                    "as_of": as_of,
                    "kind": "player_club",
                    "player": player,
                    "club": club,
                    "relevant_claim_ids": relevant,
                    "labeler": "gazette-draft",
                }
            )
            query_id += 1

        for club, last_seen, _n in clubs:
            if len(rows) >= TARGET:
                break
            as_of_dt = last_seen + timedelta(days=1)
            relevant = [
                row.id
                for row in session.execute(
                    text(
                        """
                        SELECT id
                        FROM claims
                        WHERE extraction_version = 'extract-v2'
                          AND to_club_name = :club
                          AND published_at <= :as_of
                        ORDER BY id
                        """
                    ),
                    {"club": club, "as_of": as_of_dt},
                )
            ]
            if not relevant:
                continue
            rows.append(
                {
                    "id": query_id,
                    "question": f"What's the latest on {club} targets?",
                    "as_of": as_of_dt.date().isoformat(),
                    "kind": "club",
                    "player": None,
                    "club": club,
                    "relevant_claim_ids": relevant,
                    "labeler": "gazette-draft",
                }
            )
            query_id += 1

    OUT.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
    print(f"wrote {len(rows)} queries to {OUT}")


if __name__ == "__main__":
    main()
