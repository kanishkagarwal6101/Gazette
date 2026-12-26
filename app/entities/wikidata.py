"""Look up football players and clubs on Wikidata.

Search returns cities and people who share a nickname. A hit is kept only
when the item is an association football club or player. English and
language-independent (`mul`) labels and aliases are stored, because `PSG`
is a `mul` alias of Paris Saint-Germain.
"""

import time

import httpx
from rapidfuzz import fuzz

from app.entities.match import normalize

API_URL = "https://www.wikidata.org/w/api.php"
USER_AGENT = "Gazette/0.1 (personal transfer-rumour research)"
FOOTBALL_CLUB = "Q476028"
# Some clubs are typed as a team rather than a club. Chelsea F.C. is one.
FOOTBALL_CLUB_TYPES = {
    "Q476028",  # association football club
    "Q103229495",  # men's association football team
    "Q28140340",  # women's association football team
    "Q51481377",  # women's association football club
}
FOOTBALL_PLAYER = "Q937857"
_NAME_LANGS = ("en", "mul")


def _request(url: str, *, params: dict, headers: dict, timeout: int) -> httpx.Response:
    delay = 5.0
    response: httpx.Response | None = None
    for attempt in range(6):
        try:
            response = httpx.get(url, params=params, headers=headers, timeout=timeout)
        except httpx.TimeoutException:
            print(f"wikidata timeout, waiting {delay:.0f}s")
            time.sleep(delay)
            delay = min(delay * 2, 60)
            continue
        if response.status_code != 429:
            response.raise_for_status()
            return response
        retry_after = response.headers.get("Retry-After")
        wait = float(retry_after) if retry_after and retry_after.isdigit() else delay
        print(f"wikidata 429, waiting {wait:.0f}s")
        time.sleep(wait)
        delay = min(delay * 2, 60)
    if response is None:
        raise RuntimeError("Wikidata request timed out")
    response.raise_for_status()
    return response


def _get(params: dict) -> dict:
    response = _request(
        API_URL,
        params={**params, "format": "json"},
        headers={"User-Agent": USER_AGENT},
        timeout=30,
    )
    return response.json()


def search_ids(name: str, *, limit: int = 15) -> list[str]:
    payload = _get(
        {
            "action": "wbsearchentities",
            "search": name,
            "language": "en",
            "type": "item",
            "limit": limit,
        }
    )
    return [hit["id"] for hit in payload.get("search", [])]


def get_entities(ids: list[str]) -> dict[str, dict]:
    entities: dict[str, dict] = {}
    for start in range(0, len(ids), 50):
        batch = ids[start : start + 50]
        if not batch:
            continue
        payload = _get(
            {
                "action": "wbgetentities",
                "ids": "|".join(batch),
                "props": "labels|aliases|claims",
            }
        )
        entities.update(payload.get("entities", {}))
    return entities


def _claim_ids(entity: dict, prop: str) -> set[str]:
    found: set[str] = set()
    for claim in entity.get("claims", {}).get(prop, []):
        value = claim.get("mainsnak", {}).get("datavalue", {}).get("value", {})
        if isinstance(value, dict) and value.get("id"):
            found.add(value["id"])
    return found


def is_football_club(entity: dict) -> bool:
    return bool(_claim_ids(entity, "P31") & FOOTBALL_CLUB_TYPES)


def is_football_player(entity: dict) -> bool:
    return FOOTBALL_PLAYER in _claim_ids(entity, "P106")


def entity_names(entity: dict) -> list[str]:
    names: list[str] = []
    for lang in _NAME_LANGS:
        label = entity.get("labels", {}).get(lang, {}).get("value")
        if label:
            names.append(label)
        for alias in entity.get("aliases", {}).get(lang, []):
            value = alias.get("value")
            if value:
                names.append(value)
    # Keep order, drop duplicates.
    seen: set[str] = set()
    unique: list[str] = []
    for name in names:
        if name not in seen:
            seen.add(name)
            unique.append(name)
    return unique


def canonical_name(entity: dict) -> str:
    labels = entity.get("labels", {})
    for lang in _NAME_LANGS:
        value = labels.get(lang, {}).get("value")
        if value:
            return value
    names = entity_names(entity)
    return names[0] if names else entity["id"]


def _looks_women(entity: dict) -> bool:
    label = canonical_name(entity).casefold()
    types = _claim_ids(entity, "P31")
    return (
        "women" in label
        or "ladies" in label
        or "Q28140340" in types
        or "Q51481377" in types
    )


def pick_entity(query: str, entities: list[dict], *, kind: str) -> dict | None:
    """Choose one football item for `query`, or None if the hits disagree."""
    check = is_football_club if kind == "club" else is_football_player
    typed = [entity for entity in entities if check(entity)]
    key = normalize(query)
    if not key:
        return None
    if kind == "club" and "women" not in key and "ladies" not in key:
        men = [entity for entity in typed if not _looks_women(entity)]
        if men:
            typed = men

    exact = [
        entity
        for entity in typed
        if key in {normalize(name) for name in entity_names(entity)}
    ]
    if exact:
        # Hits arrive in Wikidata search order. The first exact football hit wins.
        return exact[0]
    if len(key) < 4:
        return None

    scored: list[tuple[float, dict]] = []
    for entity in typed:
        best = max(
            (fuzz.token_set_ratio(key, normalize(name)) for name in entity_names(entity)),
            default=0.0,
        )
        scored.append((best, entity))
    scored.sort(key=lambda item: item[0], reverse=True)
    if not scored or scored[0][0] < 90:
        return None
    if len(scored) > 1 and scored[0][0] - scored[1][0] < 5:
        return None
    return scored[0][1]


def _search_pick(name: str, *, kind: str, pause_seconds: float) -> dict | None:
    ids = search_ids(name, limit=20)
    time.sleep(pause_seconds)
    if not ids:
        return None
    fetched = get_entities(ids)
    time.sleep(pause_seconds)
    entities = [fetched[item_id] for item_id in ids if item_id in fetched]
    return pick_entity(name, entities, kind=kind)


def find_entity(name: str, *, kind: str, pause_seconds: float = 1.0) -> dict | None:
    return _search_pick(name, kind=kind, pause_seconds=pause_seconds)
