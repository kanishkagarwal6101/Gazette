"""Build a cited briefing from retrieved claims."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import bindparam, select, text
from sqlalchemy.orm import Session

from app.backtest.replay import claims_as_of, reliability_as_of
from app.models import TransferOutcome, TransferWindow
from app.reliability.beta import prior
from app.retrieval.as_of import as_of_sql, resolve_as_of
from app.retrieval.claims import retrieve_claims
from app.synthesis.abstain import abstention_message, abstention_reason, relevant_claims
from app.synthesis.probability import (
    STAGE_BASE,
    claim_probability,
    recency_weight,
    rumour_probability,
)
from app.synthesis.rerank import RankedClaim, rerank_claims

DEFAULT_VERSION = "extract-v2"
DEFAULT_LIMIT = 40


@dataclass
class Citation:
    claim_id: int
    claim_text: str
    stage: str
    source: str
    url: str
    published_at: datetime
    reliability: float
    probability: float
    recency: float = 1.0
    stage_base: float = 0.0


@dataclass
class Rumour:
    player: str
    to_club: str
    probability: float
    claims: list[Citation]
    player_id: int | None = None
    stage: str = ""
    reliability: float = 0.0
    recency: float = 1.0
    stage_base: float = 0.0


@dataclass
class Briefing:
    question: str
    as_of: datetime
    abstained: bool
    reason: str | None
    briefing: str
    rumours: list[Rumour]


def _load_windows_and_outcomes(session: Session) -> tuple[list[TransferWindow], list[TransferOutcome]]:
    windows = list(session.scalars(select(TransferWindow).order_by(TransferWindow.opens_at)))
    outcomes = list(session.scalars(select(TransferOutcome)))
    return windows, outcomes


def _source_scores_as_of(session: Session, as_of: datetime) -> dict[int, tuple[int, int]]:
    windows, outcomes = _load_windows_and_outcomes(session)
    if not windows:
        return {}
    visible = claims_as_of(session, as_of=as_of)
    scores: dict[int, tuple[int, int]] = {}
    for window in windows:
        window_scores = reliability_as_of(
            visible,
            window=window,
            windows=windows,
            outcomes=outcomes,
            as_of=as_of,
        )
        for source_id, pair in window_scores.items():
            current = scores.get(source_id, prior())
            # reliability_as_of already starts from the prior, so keep the
            # stronger evidence count if two windows both scored the source.
            if pair[0] + pair[1] > current[0] + current[1]:
                scores[source_id] = pair
    return scores


def _enrich_claims(
    session: Session,
    hits: list,
    *,
    as_of: datetime,
    source_scores: dict[int, tuple[int, int]],
) -> list[RankedClaim]:
    if not hits:
        return []
    clock = resolve_as_of(as_of)
    rows = session.execute(
        text(
            f"""
            SELECT c.id, c.article_id, c.player_name, c.from_club_name, c.to_club_name,
                   c.stage, c.claim_text, c.published_at, c.player_id, c.to_club_id,
                   a.source_id, a.url, s.name AS source_name
            FROM claims c
            JOIN articles a ON a.id = c.article_id
            JOIN sources s ON s.id = a.source_id
            WHERE c.id IN :claim_ids
              AND c.{as_of_sql()}
            """
        ).bindparams(bindparam("claim_ids", expanding=True)),
        {"claim_ids": [hit.id for hit in hits], "as_of": clock},
    )
    by_id = {row.id: row for row in rows}
    hit_score = {hit.id: hit.score for hit in hits}
    enriched: list[RankedClaim] = []
    for hit in hits:
        row = by_id.get(hit.id)
        if row is None:
            continue
        alpha, beta = source_scores.get(row.source_id, prior())
        published = row.published_at
        probability = claim_probability(
            row.stage, alpha, beta, published, clock
        )
        enriched.append(
            RankedClaim(
                id=row.id,
                article_id=row.article_id,
                player_name=row.player_name,
                from_club_name=row.from_club_name,
                to_club_name=row.to_club_name,
                stage=row.stage,
                claim_text=row.claim_text,
                published_at=published,
                retrieval_score=hit_score[row.id],
                source_id=row.source_id,
                source_name=row.source_name,
                url=row.url,
                player_id=row.player_id,
                to_club_id=row.to_club_id,
                alpha=alpha,
                beta=beta,
                reliability=0.0,
                rank_score=0.0,
                probability=probability,
                recency=recency_weight(published, clock),
            )
        )
    return enriched


def group_rumours(claims: list[RankedClaim]) -> list[Rumour]:
    grouped: dict[tuple[str, str], list[RankedClaim]] = {}
    for claim in claims:
        key = (claim.player_name, claim.to_club_name)
        grouped.setdefault(key, []).append(claim)

    rumours: list[Rumour] = []
    for (player, to_club), rows in grouped.items():
        citations = [
            Citation(
                claim_id=row.id,
                claim_text=row.claim_text,
                stage=row.stage,
                source=row.source_name,
                url=row.url,
                published_at=row.published_at,
                reliability=row.reliability,
                probability=row.probability,
                recency=row.recency,
                stage_base=STAGE_BASE.get(row.stage, 0.0),
            )
            for row in rows
        ]
        player_id = next((row.player_id for row in rows if row.player_id is not None), None)
        lead = max(rows, key=lambda row: row.probability)
        rumours.append(
            Rumour(
                player=player,
                to_club=to_club,
                probability=rumour_probability([row.probability for row in rows]),
                claims=citations,
                player_id=player_id,
                stage=lead.stage,
                reliability=lead.reliability,
                recency=lead.recency,
                stage_base=STAGE_BASE.get(lead.stage, 0.0),
            )
        )
    rumours.sort(key=lambda item: item.probability, reverse=True)
    return rumours


def fallback_briefing(briefing: Briefing) -> str:
    if briefing.abstained:
        return briefing.briefing
    if not briefing.rumours:
        return "No rumours could be grouped from the retrieved claims."
    lead = briefing.rumours[0]
    percent = round(lead.probability * 100)
    extra = len(briefing.rumours) - 1
    lines = [
        (
            f"As of {briefing.as_of.date().isoformat()}, the strongest match is "
            f"{lead.player} to {lead.to_club} at {percent}%."
        )
    ]
    if extra:
        lines.append(
            f"{extra} other rumour{'s' if extra != 1 else ''} "
            "are listed below with the cited claims."
        )
    else:
        lines.append("The cited claims are listed below.")
    return "\n".join(lines)


def build_briefing(
    session: Session,
    question: str,
    *,
    as_of: datetime | None = None,
    api_key: str = "",
    embedding_model: str = "",
    synthesis_model: str = "",
    extraction_version: str = DEFAULT_VERSION,
    limit: int = DEFAULT_LIMIT,
    write_prose: bool = True,
) -> Briefing:
    clock = resolve_as_of(as_of)
    hits = retrieve_claims(
        session,
        question,
        as_of=clock,
        api_key=api_key,
        embedding_model=embedding_model,
        extraction_version=extraction_version,
        limit=limit,
    )
    source_scores = _source_scores_as_of(session, clock)
    claims = rerank_claims(
        _enrich_claims(session, hits, as_of=clock, source_scores=source_scores),
        as_of=clock,
    )
    claims = relevant_claims(question, claims)
    reason = abstention_reason(claims, as_of=clock, question=question)
    if reason is not None:
        message = abstention_message(reason, as_of=clock, stale_after_days=14)
        return Briefing(
            question=question,
            as_of=clock,
            abstained=True,
            reason=reason,
            briefing=message,
            rumours=[],
        )

    rumours = group_rumours(claims)
    result = Briefing(
        question=question,
        as_of=clock,
        abstained=False,
        reason=None,
        briefing="",
        rumours=rumours,
    )
    result.briefing = fallback_briefing(result)
    if write_prose and api_key and synthesis_model:
        from app.synthesis.llm import write_briefing

        try:
            result.briefing = write_briefing(
                result,
                api_key=api_key,
                synthesis_model=synthesis_model,
            )
        except Exception:
            result.briefing = fallback_briefing(result)
    return result
