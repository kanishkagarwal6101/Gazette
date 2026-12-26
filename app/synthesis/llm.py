"""Ask the synthesis model to write prose around computed rumour numbers."""

import json

import httpx

from app.extraction.extract import model_name
from app.synthesis.brief import Briefing

OPENAI_URL = "https://api.openai.com/v1/chat/completions"

SYSTEM_PROMPT = """You write a short football transfer briefing of two to four sentences.
Use only the rumours in the JSON.
Name the strongest rumour and its computed probability. Do not invent a new number.
Do not list every claim, source, date, or URL. The cards under the briefing already show that evidence.
If several rumours matter, mention at most three names.
If the evidence is thin, say what is missing.
"""

RESPONSE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "briefing": {"type": "string"},
    },
    "required": ["briefing"],
}


def briefing_payload(briefing: Briefing) -> dict:
    return {
        "question": briefing.question,
        "as_of": briefing.as_of.isoformat(),
        "rumours": [
            {
                "player": rumour.player,
                "to_club": rumour.to_club,
                "probability": round(rumour.probability, 4),
                "claims": [
                    {
                        "claim_text": citation.claim_text,
                        "stage": citation.stage,
                        "source": citation.source,
                        "url": citation.url,
                        "published_at": citation.published_at.isoformat(),
                        "reliability": round(citation.reliability, 4),
                    }
                    for citation in rumour.claims
                ],
            }
            for rumour in briefing.rumours
        ],
    }


def write_briefing(
    briefing: Briefing,
    *,
    api_key: str,
    synthesis_model: str,
) -> str:
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")
    response = httpx.post(
        OPENAI_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": model_name(synthesis_model),
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(briefing_payload(briefing))},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "rumour_briefing",
                    "strict": True,
                    "schema": RESPONSE_SCHEMA,
                },
            },
        },
        timeout=60,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    payload = json.loads(content)
    text = str(payload.get("briefing", "")).strip()
    if not text:
        raise RuntimeError("Synthesis model returned an empty briefing")
    return text
