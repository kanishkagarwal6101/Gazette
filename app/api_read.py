"""Read claims, player timelines, and the reliability leaderboard as of a clock."""

from datetime import datetime, timezone

from sqlalchemy import bindparam, select, text
from sqlalchemy.orm import Session

from app.backtest.replay import VisibleClaim, claims_as_of, outcome_known_as_of
from app.models import Journalist, Player, Source, TransferOutcome, TransferWindow
from app.reliability.beta import apply_resolution, prior, reliability
from app.resolve.claims import is_loan_claim, window_for
from app.retrieval.as_of import as_of_sql, resolve_as_of

DEFAULT_VERSION = "extract-v2"


def parse_as_of_param(value: str | None) -> datetime:
    if not value:
        return resolve_as_of(None)
    if len(value) == 10:
        day = datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
        return day.replace(hour=23, minute=59, second=59, microsecond=999999)
    parsed = datetime.fromisoformat(value)
    return resolve_as_of(parsed)


def uncertainty_band(alpha: int, beta: int) -> tuple[float, float]:
    """Normal approximation to a 90% band around the Beta mean."""
    total = alpha + beta
    mean = reliability(alpha, beta)
    variance = (alpha * beta) / (total * total * (total + 1))
    margin = 1.645 * (variance ** 0.5)
    return max(0.0, mean - margin), min(1.0, mean + margin)


def _windows_and_outcomes(session: Session) -> tuple[list[TransferWindow], list[TransferOutcome]]:
    windows = list(session.scalars(select(TransferWindow).order_by(TransferWindow.opens_at)))
    outcomes = list(session.scalars(select(TransferOutcome)))
    return windows, outcomes


def _claim_outcome_as_of(
    row,
    *,
    windows: list[TransferWindow],
    outcomes: list[TransferOutcome],
    as_of: datetime,
) -> str | None:
    if row.stage not in {"bid", "agreed"}:
        return None
    if row.player_id is None or row.to_club_id is None:
        return "pending"
    window = window_for(row.published_at, windows)
    if window is None:
        return "pending"
    claim = VisibleClaim(
        id=row.id,
        player_id=row.player_id,
        to_club_id=row.to_club_id,
        stage=row.stage,
        fee_text=row.fee_text,
        claim_text=row.claim_text,
        published_at=row.published_at,
        source_id=row.source_id,
        is_loan=is_loan_claim(row.fee_text, row.claim_text),
    )
    return outcome_known_as_of(claim, window=window, outcomes=outcomes, as_of=as_of)


def list_claims(
    session: Session,
    *,
    as_of: datetime,
    player: str | None = None,
    club: str | None = None,
    player_id: int | None = None,
    extraction_version: str = DEFAULT_VERSION,
) -> list[dict]:
    clock = resolve_as_of(as_of)
    windows, outcomes = _windows_and_outcomes(session)
    clauses = [
        "c.extraction_version = :version",
        f"c.{as_of_sql()}",
    ]
    params: dict = {"version": extraction_version, "as_of": clock}
    if player:
        clauses.append("c.player_name ILIKE :player")
        params["player"] = f"%{player}%"
    if club:
        clauses.append("c.to_club_name ILIKE :club")
        params["club"] = f"%{club}%"
    if player_id is not None:
        clauses.append("c.player_id = :player_id")
        params["player_id"] = player_id

    rows = session.execute(
        text(
            f"""
            SELECT c.id, c.player_id, c.to_club_id, c.player_name, c.from_club_name,
                   c.to_club_name, c.stage, c.claim_text, c.fee_text, c.published_at,
                   a.source_id, a.url, s.name AS source_name
            FROM claims c
            JOIN articles a ON a.id = c.article_id
            JOIN sources s ON s.id = a.source_id
            WHERE {' AND '.join(clauses)}
            ORDER BY c.published_at DESC, c.id DESC
            """
        ),
        params,
    )
    claims = []
    for row in rows:
        claims.append(
            {
                "id": row.id,
                "player_id": row.player_id,
                "player": row.player_name,
                "from_club": row.from_club_name,
                "to_club": row.to_club_name,
                "stage": row.stage,
                "claim_text": row.claim_text,
                "published_at": row.published_at.isoformat(),
                "source": row.source_name,
                "url": row.url,
                "outcome": _claim_outcome_as_of(
                    row, windows=windows, outcomes=outcomes, as_of=clock
                ),
            }
        )
    return claims


def player_timeline(session: Session, player_id: int, *, as_of: datetime) -> dict | None:
    player = session.get(Player, player_id)
    if player is None:
        return None
    clock = resolve_as_of(as_of)
    return {
        "id": player.id,
        "name": player.canonical_name,
        "wikidata_id": player.wikidata_id,
        "as_of": clock.isoformat(),
        "claims": list_claims(session, as_of=clock, player_id=player_id),
    }


def _score_row(entity_type: str, entity_id: int, name: str, alpha: int, beta: int) -> dict:
    low, high = uncertainty_band(alpha, beta)
    return {
        "entity_type": entity_type,
        "entity_id": entity_id,
        "name": name,
        "alpha": alpha,
        "beta": beta,
        "reliability": round(reliability(alpha, beta), 4),
        "low": round(low, 4),
        "high": round(high, 4),
    }


def leaderboard(session: Session, *, as_of: datetime) -> dict:
    """Rebuild scores from resolutions known by as_of, then sort by the lower band."""
    clock = resolve_as_of(as_of)
    windows, outcomes = _windows_and_outcomes(session)
    visible = claims_as_of(session, as_of=clock)
    source_scores = {source.id: prior() for source in session.scalars(select(Source))}
    journalist_scores = {
        journalist.id: prior() for journalist in session.scalars(select(Journalist))
    }

    journalist_by_claim = {}
    if visible:
        rows = session.execute(
            text(
                """
                SELECT c.id, a.journalist_id
                FROM claims c
                JOIN articles a ON a.id = c.article_id
                WHERE c.id IN :claim_ids
                """
            ).bindparams(bindparam("claim_ids", expanding=True)),
            {"claim_ids": [claim.id for claim in visible]},
        )
        journalist_by_claim = {row.id: row.journalist_id for row in rows}

    for claim in visible:
        window = window_for(claim.published_at, windows)
        if window is None:
            continue
        outcome = outcome_known_as_of(
            claim, window=window, outcomes=outcomes, as_of=clock
        )
        if outcome not in {"true", "false"}:
            continue
        alpha, beta = source_scores.get(claim.source_id, prior())
        source_scores[claim.source_id] = apply_resolution(alpha, beta, outcome)
        journalist_id = journalist_by_claim.get(claim.id)
        if journalist_id is not None:
            j_alpha, j_beta = journalist_scores.get(journalist_id, prior())
            journalist_scores[journalist_id] = apply_resolution(j_alpha, j_beta, outcome)

    sources = {
        source.id: source.name for source in session.scalars(select(Source))
    }
    journalists = {
        journalist.id: journalist.name for journalist in session.scalars(select(Journalist))
    }
    rows = [
        _score_row("source", source_id, sources[source_id], alpha, beta)
        for source_id, (alpha, beta) in source_scores.items()
    ]
    rows.extend(
        _score_row("journalist", journalist_id, journalists[journalist_id], alpha, beta)
        for journalist_id, (alpha, beta) in journalist_scores.items()
    )
    rows.sort(key=lambda row: (row["low"], row["reliability"], row["name"]), reverse=True)
    return {"as_of": clock.isoformat(), "rows": rows}
