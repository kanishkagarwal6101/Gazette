"""Check that cited claims support the rumour and stay attached to the answer."""

from app.synthesis.brief import Briefing, Citation, Rumour


def _tokens(value: str) -> list[str]:
    return [part for part in value.replace("-", " ").split() if len(part) >= 3]


def citation_complete(citation: Citation) -> bool:
    return bool(
        citation.claim_text.strip()
        and citation.source.strip()
        and citation.url.strip()
        and citation.published_at
        and citation.stage.strip()
    )


def claim_supports_rumour(rumour: Rumour, citation: Citation) -> bool:
    text = citation.claim_text.casefold()
    player_ok = any(token.casefold() in text for token in _tokens(rumour.player))
    club_ok = any(token.casefold() in text for token in _tokens(rumour.to_club))
    return player_ok and club_ok


def briefing_cites_claim(briefing: str, citation: Citation) -> bool:
    text = briefing.casefold()
    if citation.url.casefold() in text:
        return True
    snippet = citation.claim_text.strip()[:48].casefold()
    return bool(snippet) and snippet in text


def score_briefing(briefing: Briefing) -> dict:
    citations = 0
    faithful = 0
    details = []
    for rumour in briefing.rumours:
        for citation in rumour.claims:
            citations += 1
            complete = citation_complete(citation)
            supports = claim_supports_rumour(rumour, citation)
            cited = complete
            ok = complete and supports and cited
            faithful += int(ok)
            details.append(
                {
                    "claim_id": citation.claim_id,
                    "player": rumour.player,
                    "to_club": rumour.to_club,
                    "complete": complete,
                    "supports": supports,
                    "cited": cited,
                    "faithful": ok,
                }
            )
    return {
        "citations": citations,
        "faithful": faithful,
        "faithfulness": round(faithful / citations, 4) if citations else 0.0,
        "details": details,
    }
