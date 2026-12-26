"""Abstain when the retrieved evidence is missing or too old."""

import re
import unicodedata
from datetime import datetime

from app.synthesis.probability import age_days
from app.synthesis.rerank import RankedClaim

STALE_AFTER_DAYS = 14.0
GENERIC_WORDS = {
    "about",
    "club",
    "deal",
    "football",
    "latest",
    "linked",
    "news",
    "player",
    "rumour",
    "rumours",
    "signed",
    "signing",
    "summer",
    "target",
    "targets",
    "transfer",
    "transfers",
    "what",
    "whats",
    "window",
}
POSITION_WORDS = {
    "midfield": {"midfield", "midfielder", "midfielders"},
    "defence": {"defender", "defenders", "defence", "defense"},
    "attack": {"striker", "strikers", "forward", "forwards", "winger", "wingers"},
    "keeper": {"goalkeeper", "goalkeepers", "keeper", "keepers"},
}
ROLE_WORDS = {word for group in POSITION_WORDS.values() for word in group}
DESTINATION_HINTS = {"target", "targets", "linked", "sign", "signing", "join", "joining"}


def _fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    stripped = "".join(char for char in decomposed if not unicodedata.combining(char))
    return stripped.casefold()


def content_words(question: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", _fold(question))
    return [
        word
        for word in words
        if len(word) >= 4 and word not in GENERIC_WORDS and word not in ROLE_WORDS
    ]


def _phrase_in(haystack: str, phrase: str) -> bool:
    if not phrase:
        return False
    return re.search(rf"(^|[^a-z0-9]){re.escape(phrase)}([^a-z0-9]|$)", haystack) is not None


def _longest_names(names: set[str]) -> set[str]:
    return {name for name in names if not any(name != other and name in other for other in names)}


def named_clubs(question: str, claims: list[RankedClaim]) -> set[str]:
    """Club names from the retrieved claims that appear as a phrase in the question."""
    folded = _fold(question)
    found: set[str] = set()
    for claim in claims:
        for raw in (claim.to_club_name, claim.from_club_name):
            if raw and _phrase_in(folded, _fold(raw)):
                found.add(_fold(raw))
    return _longest_names(found)


def _wants_destination(question: str) -> bool:
    words = set(re.findall(r"[a-z0-9]+", _fold(question)))
    return bool(words & DESTINATION_HINTS)


def _club_fits(claim: RankedClaim, clubs: set[str], *, destination_only: bool) -> bool:
    destination = _fold(claim.to_club_name)
    origin = _fold(claim.from_club_name or "")
    if destination in clubs:
        return True
    return (not destination_only) and origin in clubs


def _asked_roles(question: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9]+", _fold(question)))
    return {role for role, group in POSITION_WORDS.items() if words & group}


def _claim_roles(claim: RankedClaim) -> set[str]:
    words = set(re.findall(r"[a-z0-9]+", _claim_blob(claim)))
    return {role for role, group in POSITION_WORDS.items() if words & group}


def _position_fits(question: str, claim: RankedClaim) -> bool:
    asked = _asked_roles(question)
    if not asked:
        return True
    found = _claim_roles(claim)
    if not found:
        return True
    return bool(found & asked)


def _claim_blob(claim: RankedClaim) -> str:
    return _fold(
        " ".join(
            [
                claim.player_name,
                claim.to_club_name,
                claim.from_club_name or "",
                claim.claim_text,
            ]
        )
    )


def _club_blob(claim: RankedClaim) -> str:
    return _fold(f"{claim.to_club_name} {claim.from_club_name or ''}")


def relevant_claims(question: str, claims: list[RankedClaim]) -> list[RankedClaim]:
    """Keep claims that match the question. Prefer a named player when one is asked about."""
    words = content_words(question)
    clubs = named_clubs(question, claims)
    destination_only = _wants_destination(question)
    if not words and not clubs and not _asked_roles(question):
        return list(claims)

    player_hits = [
        claim
        for claim in claims
        if any(word in _fold(claim.player_name) for word in words)
    ]
    if player_hits:
        kept = player_hits
        if clubs:
            kept = [
                claim
                for claim in kept
                if _club_fits(claim, clubs, destination_only=False)
            ]
        return [claim for claim in kept if _position_fits(question, claim)]

    kept = list(claims)
    if clubs:
        kept = [
            claim
            for claim in kept
            if _club_fits(claim, clubs, destination_only=destination_only)
        ]
    elif words:
        clubish = [
            word
            for word in words
            if any(word in _club_blob(claim) for claim in claims)
        ]
        if clubish:
            kept = [
                claim
                for claim in kept
                if all(
                    word in _club_blob(claim) or word in _fold(claim.player_name)
                    for word in clubish
                )
            ]
        else:
            kept = [
                claim
                for claim in kept
                if any(
                    word in _fold(claim.to_club_name) or word in _fold(claim.player_name)
                    for word in words
                )
            ]
    return [claim for claim in kept if _position_fits(question, claim)]


def claims_match_question(question: str, claims: list[RankedClaim]) -> bool:
    return bool(relevant_claims(question, claims))


def abstention_reason(
    claims: list[RankedClaim],
    *,
    as_of: datetime,
    question: str = "",
    stale_after_days: float = STALE_AFTER_DAYS,
) -> str | None:
    """Return why the engine should abstain, or None if it can answer."""
    if not claims or (question and not claims_match_question(question, claims)):
        return "thin"
    newest = max(claim.published_at for claim in claims)
    if age_days(newest, as_of) > stale_after_days:
        return "stale"
    return None


def abstention_message(reason: str, *, as_of: datetime, stale_after_days: float) -> str:
    if reason == "thin":
        return (
            "The evidence is too thin to answer. No claims published by "
            f"{as_of.date().isoformat()} matched this question."
        )
    return (
        "The best evidence is too old to answer. The newest matching claim is "
        f"more than {int(stale_after_days)} days before {as_of.date().isoformat()}."
    )
