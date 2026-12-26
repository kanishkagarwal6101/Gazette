"""Store one Wikipedia window and resolve player and club ids.

Wikipedia is the outcome list. Wikidata, through the existing alias tables,
is how those names become the same ids claims already use.
"""

from dataclasses import dataclass, field

import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.entities.match import lookup, normalize
from app.entities.resolve import CLUB_QUERY, _store_club, ensure_name, load_index
from app.entities.wikidata import (
    canonical_name,
    entity_names,
    get_entities,
    is_football_club,
    search_ids,
)
from app.models import ClubAlias, PlayerAlias, TransferOutcome, TransferWindow
from app.outcomes.wikipedia import ParsedWindow

# Wikipedia's English list uses short club names that Wikidata search ranks
# below cities and disambiguation pages. These queries are the football clubs.
OUTCOME_CLUB_QUERY = {
    "aik": "AIK Fotboll",
    "al qadsiah": "Al Qadsiah FC",
    "almeria": "UD Almería",
    "annecy": "FC Annecy",
    "bahia": "Esporte Clube Bahia",
    "basel": "FC Basel",
    "brest": "Stade Brestois 29",
    "clermont": "Clermont Foot",
    "elche": "Elche CF",
    "emmen": "FC Emmen",
    "genk": "KRC Genk",
    "la louviere": "RAAL La Louvière",
    "lechia gdansk": "KS Lechia Gdańsk",
    "lommel": "Lommel SK",
    "nice": "OGC Nice",
    "novi pazar": "FK Novi Pazar",
    "osasuna": "CA Osasuna",
    "palmeiras": "Sociedade Esportiva Palmeiras",
    "reims": "Stade de Reims",
    "roma": "AS Roma",
    "sint truiden": "Sint-Truidense V.V.",
    "tolima": "Deportes Tolima",
    "utrecht": "FC Utrecht",
    "volendam": "FC Volendam",
    "waterford": "Waterford FC",
}


@dataclass
class LoadStats:
    outcomes: int = 0
    inserted: int = 0
    updated: int = 0
    players_resolved: int = 0
    to_clubs_resolved: int = 0
    lookups: int = 0
    unmatched: list[dict] = field(default_factory=list)


@dataclass
class LookupBudget:
    remaining: int | None = None
    used: int = 0

    def take(self) -> bool:
        if self.remaining is None:
            self.used += 1
            return True
        if self.remaining <= 0:
            return False
        self.remaining -= 1
        self.used += 1
        return True


def load_window(
    session: Session,
    parsed: ParsedWindow,
    *,
    pause_seconds: float = 1.0,
    resolve: bool = True,
    max_lookups: int | None = None,
    skip_unmatched: set[tuple[str, str]] | None = None,
) -> LoadStats:
    window = session.scalar(select(TransferWindow).where(TransferWindow.name == parsed.name))
    if window is None:
        window = TransferWindow(
            name=parsed.name,
            opens_at=parsed.opens_at,
            closes_at=parsed.closes_at,
            source_url=parsed.source_url,
        )
        session.add(window)
    else:
        window.opens_at = parsed.opens_at
        window.closes_at = parsed.closes_at
        window.source_url = parsed.source_url
    session.flush()

    stats = LoadStats(outcomes=len(parsed.outcomes))
    player_index = load_index(session, kind="player")
    club_index = load_index(session, kind="club")
    resolved: dict[tuple[str, str], int | None] = {}
    seen_unmatched: set[tuple[str, str]] = set()
    budget = LookupBudget(remaining=max_lookups)
    skip_unmatched = skip_unmatched or set()
    if resolve:
        _seed_resolved(session, parsed.name, resolved, player_index, club_index)

    for outcome in parsed.outcomes:
        player_id = None
        from_club_id = None
        to_club_id = None
        if resolve:
            player_id = _resolve(
                session,
                "player",
                outcome.player_name,
                player_index,
                resolved,
                pause_seconds,
                budget,
                skip_unmatched,
            )
            to_club_id = _resolve(
                session,
                "club",
                outcome.to_club_name,
                club_index,
                resolved,
                pause_seconds,
                budget,
                skip_unmatched,
            )
            if outcome.from_club_name:
                from_club_id = _resolve(
                    session,
                    "club",
                    outcome.from_club_name,
                    club_index,
                    resolved,
                    pause_seconds,
                    budget,
                    skip_unmatched,
                )
        row = session.scalar(
            select(TransferOutcome).where(
                TransferOutcome.window == parsed.name,
                TransferOutcome.player_name == outcome.player_name,
                TransferOutcome.to_club_name == outcome.to_club_name,
                TransferOutcome.completed_at == outcome.completed_at,
                TransferOutcome.is_loan == outcome.is_loan,
            )
        )
        if row is None:
            row = TransferOutcome(
                window=parsed.name,
                player_name=outcome.player_name,
                to_club_name=outcome.to_club_name,
                completed_at=outcome.completed_at,
                is_loan=outcome.is_loan,
                source_url=parsed.source_url,
            )
            session.add(row)
            stats.inserted += 1
        else:
            stats.updated += 1
        if player_id is not None:
            row.player_id = player_id
        if from_club_id is not None:
            row.from_club_id = from_club_id
        if to_club_id is not None:
            row.to_club_id = to_club_id
        row.from_club_name = outcome.from_club_name
        row.fee_text = outcome.fee_text
        row.source_url = parsed.source_url
        if row.player_id is not None:
            stats.players_resolved += 1
        if row.to_club_id is not None:
            stats.to_clubs_resolved += 1
        for kind, name, entity_id in (
            ("player", outcome.player_name, row.player_id),
            ("club", outcome.to_club_name, row.to_club_id),
            ("club", outcome.from_club_name, row.from_club_id),
        ):
            if not resolve or not name or entity_id is not None:
                continue
            key = (kind, name)
            if resolved.get(key) is None and key in resolved and key not in seen_unmatched:
                seen_unmatched.add(key)
                stats.unmatched.append({"kind": kind, "name": name})
        session.commit()
    stats.lookups = budget.used
    return stats


def _resolve(
    session: Session,
    kind: str,
    name: str,
    index,
    resolved: dict[tuple[str, str], int | None],
    pause_seconds: float,
    budget: LookupBudget,
    skip_unmatched: set[tuple[str, str]],
) -> int | None:
    key = (kind, name)
    if key in resolved:
        return resolved[key]
    found = lookup_existing(name, kind=kind, index=index)
    if found is not None:
        resolved[key] = found
        return found
    if key in skip_unmatched:
        resolved[key] = None
        return None
    if not budget.take():
        return None
    query = name
    if kind == "club":
        query = OUTCOME_CLUB_QUERY.get(normalize(name), name)
    entity_id = ensure_name(
        session,
        query,
        kind=kind,
        index=index,
        pause_seconds=pause_seconds,
    )
    if entity_id is None and kind == "club":
        entity_id = _unique_club_token(session, query, index, pause_seconds)
    if entity_id is not None:
        _remember_alias(session, kind, entity_id, name, index)
        if query != name:
            _remember_alias(session, kind, entity_id, query, index)
    resolved[key] = entity_id
    return entity_id


def _remember_alias(session: Session, kind: str, entity_id: int, name: str, index) -> None:
    """Keep the Wikipedia spelling so the next pass does not search Wikidata again."""
    key = normalize(name)
    owners = index.exact.get(key, set())
    if owners and entity_id not in owners:
        return
    index.add(entity_id, name)
    if kind == "player":
        exists = session.scalar(
            select(PlayerAlias).where(PlayerAlias.player_id == entity_id, PlayerAlias.alias == name)
        )
        if exists is None:
            session.add(PlayerAlias(player_id=entity_id, alias=name))
    else:
        exists = session.scalar(
            select(ClubAlias).where(ClubAlias.club_id == entity_id, ClubAlias.alias == name)
        )
        if exists is None:
            session.add(ClubAlias(club_id=entity_id, alias=name))
    session.commit()


def _unique_club_token(session: Session, name: str, index, pause_seconds: float) -> int | None:
    """Accept a short Wikipedia club name when only one football club contains that token."""
    key = normalize(name)
    if len(key) < 4:
        return None
    ids = search_ids(name, limit=20)
    time.sleep(pause_seconds)
    if not ids:
        return None
    fetched = get_entities(ids)
    time.sleep(pause_seconds)
    hits = []
    for item_id in ids:
        entity = fetched.get(item_id)
        if entity is None or not is_football_club(entity):
            continue
        label = canonical_name(entity).casefold()
        if "women" in label or "ladies" in label:
            continue
        names = {normalize(item) for item in entity_names(entity)}
        if any(key == item or key in item.split() for item in names):
            hits.append(entity)
    unique = {entity["id"]: entity for entity in hits}
    if len(unique) != 1:
        return None
    stored = _store_club(session, next(iter(unique.values())), name)
    session.commit()
    print(f"loaded club: {name} -> {stored.wikidata_id}")
    index.add(stored.id, stored.canonical_name)
    return stored.id


def _seed_resolved(
    session: Session,
    window: str,
    resolved: dict[tuple[str, str], int | None],
    player_index,
    club_index,
) -> None:
    rows = session.scalars(select(TransferOutcome).where(TransferOutcome.window == window))
    for row in rows:
        if row.player_id is not None:
            resolved[("player", row.player_name)] = row.player_id
            _remember_alias(session, "player", row.player_id, row.player_name, player_index)
        if row.to_club_id is not None:
            resolved[("club", row.to_club_name)] = row.to_club_id
            _remember_alias(session, "club", row.to_club_id, row.to_club_name, club_index)
        if row.from_club_id is not None and row.from_club_name:
            resolved[("club", row.from_club_name)] = row.from_club_id
            _remember_alias(session, "club", row.from_club_id, row.from_club_name, club_index)


def lookup_existing(name: str, *, kind: str, index) -> int | None:
    query = name
    if kind == "club":
        query = OUTCOME_CLUB_QUERY.get(normalize(name), CLUB_QUERY.get(normalize(name), name))
    found = lookup(query, index)
    if found is None and query != name:
        found = lookup(name, index)
    return found
