from datetime import datetime

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.api_read import leaderboard, list_claims, parse_as_of_param, player_timeline
from app.config import settings
from app.db import SessionLocal
from app.retrieval.as_of import resolve_as_of
from app.synthesis.brief import Briefing, build_briefing

app = FastAPI(title="Gazette", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    as_of: datetime | None = None


def _briefing_json(briefing: Briefing) -> dict:
    return {
        "question": briefing.question,
        "as_of": briefing.as_of.isoformat(),
        "abstained": briefing.abstained,
        "reason": briefing.reason,
        "briefing": briefing.briefing,
        "rumours": [
            {
                "player": rumour.player,
                "player_id": rumour.player_id,
                "to_club": rumour.to_club,
                "probability": round(rumour.probability, 4),
                "stage": rumour.stage,
                "stage_base": round(rumour.stage_base, 4),
                "reliability": round(rumour.reliability, 4),
                "recency": round(rumour.recency, 4),
                "claims": [
                    {
                        "claim_id": citation.claim_id,
                        "claim_text": citation.claim_text,
                        "stage": citation.stage,
                        "source": citation.source,
                        "url": citation.url,
                        "published_at": citation.published_at.isoformat(),
                        "reliability": round(citation.reliability, 4),
                        "recency": round(citation.recency, 4),
                        "stage_base": round(citation.stage_base, 4),
                    }
                    for citation in rumour.claims
                ],
            }
            for rumour in briefing.rumours
        ],
    }


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check for the API process."""
    return {"status": "ok"}


@app.post("/ask")
def ask(body: AskRequest) -> dict:
    """Return a cited briefing. Probabilities are computed in code."""
    clock = resolve_as_of(body.as_of)
    with SessionLocal() as session:
        briefing = build_briefing(
            session,
            body.question,
            as_of=clock,
            api_key=settings.openai_api_key,
            embedding_model=settings.embedding_model,
            synthesis_model=settings.synthesis_model,
        )
    return _briefing_json(briefing)


@app.get("/claims")
def claims(
    player: str | None = None,
    club: str | None = None,
    as_of: str | None = Query(default=None),
) -> dict:
    """List stored claims published by as_of."""
    clock = parse_as_of_param(as_of)
    with SessionLocal() as session:
        rows = list_claims(session, as_of=clock, player=player, club=club)
    return {"as_of": clock.isoformat(), "claims": rows}


@app.get("/sources/leaderboard")
def sources_leaderboard(as_of: str | None = Query(default=None)) -> dict:
    """Reliability table rebuilt from resolutions known by as_of."""
    clock = parse_as_of_param(as_of)
    with SessionLocal() as session:
        return leaderboard(session, as_of=clock)


@app.get("/players/{player_id}")
def player_page(player_id: int, as_of: str | None = Query(default=None)) -> dict:
    """One player's rumour timeline as of the requested clock."""
    clock = parse_as_of_param(as_of)
    with SessionLocal() as session:
        payload = player_timeline(session, player_id, as_of=clock)
    if payload is None:
        raise HTTPException(status_code=404, detail="Player not found")
    return payload
