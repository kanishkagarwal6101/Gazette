"""Fill claim player and club ids from the alias tables.

A name that is not already an alias is looked up on Wikidata. The written
claim text is left unchanged. A name that stays unmatched is returned for
review and the id stays empty.
"""

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.entities.match import AliasIndex, is_junk, lookup, normalize
from app.entities.wikidata import canonical_name, entity_names, find_entity
from app.models import Claim, Club, ClubAlias, Player, PlayerAlias

# Short names that Wikidata search ranks onto the wrong club in this corpus.
CLUB_QUERY = {
    "qpr": "Queens Park Rangers",
    "sporting": "Sporting Lisbon",
    "london city": "London City Lionesses",
}


@dataclass
class ResolveStats:
    claims: int = 0
    players_resolved: int = 0
    to_clubs_resolved: int = 0
    from_clubs_resolved: int = 0
    from_clubs_present: int = 0
    unmatched: list[dict] = field(default_factory=list)


def load_index(session: Session, *, kind: str) -> AliasIndex:
    index = AliasIndex()
    if kind == "player":
        rows = session.execute(
            select(Player.id, Player.canonical_name, PlayerAlias.alias).outerjoin(
                PlayerAlias, PlayerAlias.player_id == Player.id
            )
        )
        for entity_id, canonical, alias in rows:
            index.add(entity_id, canonical)
            if alias:
                index.add(entity_id, alias)
        return index

    rows = session.execute(
        select(Club.id, Club.canonical_name, ClubAlias.alias).outerjoin(
            ClubAlias, ClubAlias.club_id == Club.id
        )
    )
    for entity_id, canonical, alias in rows:
        index.add(entity_id, canonical)
        if alias:
            index.add(entity_id, alias)
    return index


def _store_player(session: Session, entity: dict, extra_alias: str) -> Player:
    wikidata_id = entity["id"]
    player = session.scalar(select(Player).where(Player.wikidata_id == wikidata_id))
    if player is None:
        player = Player(wikidata_id=wikidata_id, canonical_name=canonical_name(entity))
        session.add(player)
        session.flush()
    aliases = entity_names(entity) + [player.canonical_name]
    if extra_alias and normalize(extra_alias) in {normalize(alias) for alias in aliases}:
        aliases.append(extra_alias)
    existing = {
        alias
        for alias in session.scalars(
            select(PlayerAlias.alias).where(PlayerAlias.player_id == player.id)
        )
    }
    for alias in aliases:
        if alias and alias not in existing:
            session.add(PlayerAlias(player_id=player.id, alias=alias))
            existing.add(alias)
    session.flush()
    return player


def _store_club(session: Session, entity: dict, extra_alias: str) -> Club:
    wikidata_id = entity["id"]
    club = session.scalar(select(Club).where(Club.wikidata_id == wikidata_id))
    if club is None:
        club = Club(wikidata_id=wikidata_id, canonical_name=canonical_name(entity))
        session.add(club)
        session.flush()
    aliases = entity_names(entity) + [club.canonical_name]
    if extra_alias and normalize(extra_alias) in {normalize(alias) for alias in aliases}:
        aliases.append(extra_alias)
    existing = {
        alias
        for alias in session.scalars(
            select(ClubAlias.alias).where(ClubAlias.club_id == club.id)
        )
    }
    for alias in aliases:
        if alias and alias not in existing:
            session.add(ClubAlias(club_id=club.id, alias=alias))
            existing.add(alias)
    session.flush()
    return club


def ensure_name(
    session: Session,
    name: str | None,
    *,
    kind: str,
    index: AliasIndex,
    pause_seconds: float,
) -> int | None:
    query = name
    if kind == "club" and name:
        query = CLUB_QUERY.get(normalize(name), name)
    found = lookup(query, index)
    if found is None and query != name:
        found = lookup(name, index)
    if found is not None or is_junk(name):
        return found
    entity = find_entity(query or "", kind=kind, pause_seconds=pause_seconds)
    if entity is None:
        return None
    # A bare first name must not attach to a longer canonical name.
    if kind == "player" and name and len(normalize(name).split()) == 1:
        if normalize(canonical_name(entity)) != normalize(name):
            return None
    if kind == "player":
        stored = _store_player(session, entity, name or "")
    else:
        stored = _store_club(session, entity, name or "")
    for alias in entity_names(entity) + [stored.canonical_name]:
        index.add(stored.id, alias)
    if kind == "club" and name and query != name:
        index.add(stored.id, name)
        already = session.scalar(
            select(ClubAlias).where(ClubAlias.club_id == stored.id, ClubAlias.alias == name)
        )
        if already is None:
            session.add(ClubAlias(club_id=stored.id, alias=name))
    # Keep a long Wikidata pass if a later name fails.
    session.commit()
    print(f"loaded {kind}: {name} -> {stored.wikidata_id}")
    return stored.id


def resolve_claims(
    session: Session,
    *,
    extraction_version: str,
    pause_seconds: float = 1.0,
    skip_unmatched: set[tuple[str, str]] | None = None,
) -> ResolveStats:
    claims = list(
        session.scalars(
            select(Claim)
            .where(Claim.extraction_version == extraction_version)
            .order_by(Claim.id)
        )
    )
    stats = ResolveStats(claims=len(claims))
    player_index = load_index(session, kind="player")
    club_index = load_index(session, kind="club")
    seen_unmatched: set[tuple[str, str]] = set()
    skip_unmatched = skip_unmatched or set()

    names: list[tuple[str, str]] = []
    for claim in claims:
        names.append(("player", claim.player_name))
        names.append(("club", claim.to_club_name))
        if claim.from_club_name:
            names.append(("club", claim.from_club_name))

    resolved: dict[tuple[str, str], int | None] = {}
    for kind, name in names:
        key = (kind, name)
        if key in resolved:
            continue
        index = player_index if kind == "player" else club_index
        lookup_name = CLUB_QUERY.get(normalize(name), name) if kind == "club" else name
        if key in skip_unmatched and lookup(lookup_name, index) is None and lookup(name, index) is None:
            resolved[key] = None
        else:
            resolved[key] = ensure_name(
                session,
                name,
                kind=kind,
                index=index,
                pause_seconds=pause_seconds,
            )
        if resolved[key] is None and not is_junk(name) and key not in seen_unmatched:
            seen_unmatched.add(key)
            stats.unmatched.append({"kind": kind, "name": name})
            print(f"unmatched {kind}: {name}")

    for claim in claims:
        claim.player_id = resolved.get(("player", claim.player_name))
        claim.to_club_id = resolved.get(("club", claim.to_club_name))
        if claim.player_id is not None:
            stats.players_resolved += 1
        if claim.to_club_id is not None:
            stats.to_clubs_resolved += 1
        if claim.from_club_name and not is_junk(claim.from_club_name):
            stats.from_clubs_present += 1
            claim.from_club_id = resolved.get(("club", claim.from_club_name))
            if claim.from_club_id is not None:
                stats.from_clubs_resolved += 1
        else:
            claim.from_club_id = None

    session.flush()
    return stats
