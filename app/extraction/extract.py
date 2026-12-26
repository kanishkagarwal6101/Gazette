"""Turn one article into claims, then keep only spans that are in the article."""

import json
import re

import httpx
from pydantic import ValidationError

from app.extraction.prompt import EXTRACT_V2_PROMPT, PROMPT_VERSION, RESPONSE_SCHEMA, SYSTEM_PROMPT
from app.extraction.schema import STAGE_RANK, ExtractedClaim
from app.models import Article

OPENAI_URL = "https://api.openai.com/v1/chat/completions"


def article_text(article: Article, *, include_published: bool = True) -> str:
    parts = []
    if include_published:
        parts.append(f"Published: {article.published_at.date().isoformat()}")
    parts.append(article.title)
    if article.summary:
        parts.append(article.summary)
    if article.body:
        parts.append(article.body)
    return "\n".join(parts)


def journalist_name(article: Article) -> str | None:
    raw = article.raw_json or {}
    fields = raw.get("fields") if isinstance(raw, dict) else None
    if isinstance(fields, dict) and fields.get("byline"):
        return str(fields["byline"])
    return None


def locate_span(claim: ExtractedClaim, text: str) -> str | None:
    """Return a span that is actually in the article, or None if the claim cannot be anchored."""
    span = claim.claim_text.strip()
    if span in text:
        return span
    trimmed = span.rstrip(".,;:!? ")
    if trimmed and trimmed in text:
        return trimmed
    token = claim.player.split()[-1]
    if len(token) < 4:
        return None
    for piece in re.split(r"(?<=[.!?])\s+|\n", text):
        piece = piece.strip()
        if piece and token.casefold() in piece.casefold() and piece in text:
            return piece
    return None


_TRANSFER_CUE = re.compile(
    r"sign|join|bid|loan|linked|target|agree|fee|move|transfer|talks|interest|keen|medical|deal|offer",
    re.I,
)


def _current_club_only(claim: ExtractedClaim, span: str) -> bool:
    """A name followed by a club in brackets is a current club, not a transfer."""
    bracket = f"{claim.player} ({claim.to_club})"
    return bracket.casefold() in span.casefold() and _TRANSFER_CUE.search(span) is None


def keep_claims(
    claims: list[ExtractedClaim],
    text: str,
    *,
    later_filters: bool = True,
) -> list[ExtractedClaim]:
    """Drop a claim that cannot be anchored in the article, and keep the strongest stage."""
    best: dict[tuple[str, str], ExtractedClaim] = {}
    for claim in claims:
        destination = claim.to_club.strip().casefold()
        blocked = {"", "null", "none"}
        if later_filters:
            blocked |= {"/"}
        if destination in blocked or (later_filters and destination.startswith("various")):
            continue
        span = locate_span(claim, text)
        if later_filters and span is not None and _current_club_only(claim, span):
            continue
        if span is None:
            continue
        claim = claim.model_copy(update={"claim_text": span})
        key = (claim.player.casefold(), claim.to_club.casefold())
        current = best.get(key)
        if current is None or STAGE_RANK[claim.stage] > STAGE_RANK[current.stage]:
            best[key] = claim
    return list(best.values())


def model_name(extraction_model: str) -> str:
    return extraction_model.split("/", 1)[-1]


def extract_claims(
    article: Article,
    *,
    api_key: str,
    extraction_model: str,
    prompt_version: str = PROMPT_VERSION,
) -> list[ExtractedClaim]:
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")
    if article.duplicate_of is not None:
        return []

    use_v2 = prompt_version == "extract-v2"
    text = article_text(article, include_published=not use_v2)
    system_prompt = EXTRACT_V2_PROMPT if use_v2 else SYSTEM_PROMPT
    response = httpx.post(
        OPENAI_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": model_name(extraction_model),
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "claim_extraction",
                    "strict": True,
                    "schema": RESPONSE_SCHEMA,
                },
            },
        },
        timeout=180,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    payload = json.loads(content)
    claims: list[ExtractedClaim] = []
    for item in payload.get("claims", []):
        try:
            claims.append(ExtractedClaim.model_validate(item))
        except ValidationError:
            continue
    return keep_claims(claims, text, later_filters=not use_v2)


def extraction_version() -> str:
    return PROMPT_VERSION
