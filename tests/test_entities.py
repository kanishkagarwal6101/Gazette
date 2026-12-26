from app.entities.match import AliasIndex, lookup
from app.entities.wikidata import pick_entity


def _index(*pairs: tuple[int, str]) -> AliasIndex:
    index = AliasIndex()
    for entity_id, alias in pairs:
        index.add(entity_id, alias)
    return index


def test_man_utd_and_manchester_united_resolve_to_the_same_club() -> None:
    clubs = _index(
        (1, "Manchester United F.C."),
        (1, "Manchester United"),
        (1, "Man Utd"),
        (2, "Manchester City"),
    )
    assert lookup("Man Utd", clubs) == 1
    assert lookup("Manchester United", clubs) == 1
    assert lookup("Manchester City", clubs) == 2


def test_ambiguous_alias_stays_unmatched() -> None:
    clubs = _index((1, "United"), (2, "United"), (1, "Manchester United"))
    assert lookup("United", clubs) is None
    assert lookup("Manchester United", clubs) == 1


def test_short_unknown_name_is_not_fuzzy_matched() -> None:
    clubs = _index((1, "Paris Saint-Germain FC"), (1, "PSG"))
    assert lookup("PSG", clubs) == 1
    assert lookup("PSX", clubs) is None


def test_fuzzy_match_accepts_a_close_unique_club_name() -> None:
    clubs = _index((1, "Manchester United"), (2, "Manchester City"))
    assert lookup("Manchester Utd", clubs) == 1
    assert lookup("Manchester Unitedd", clubs) == 1


def _club(qid: str, label: str, aliases: list[str], *, football: bool = True) -> dict:
    claims = {}
    if football:
        claims["P31"] = [{"mainsnak": {"datavalue": {"value": {"id": "Q476028"}}}}]
    return {
        "id": qid,
        "labels": {"en": {"value": label}},
        "aliases": {"en": [{"value": alias} for alias in aliases]},
        "claims": claims,
    }


def _player(qid: str, label: str, aliases: list[str], *, football: bool = True) -> dict:
    claims = {"P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q5"}}}}]}
    if football:
        claims["P106"] = [{"mainsnak": {"datavalue": {"value": {"id": "Q937857"}}}}]
    return {
        "id": qid,
        "labels": {"en": {"value": label}},
        "aliases": {"mul": [{"value": alias} for alias in aliases]},
        "claims": claims,
    }


def test_pick_entity_prefers_the_mens_club_when_the_query_does_not_say_women() -> None:
    women = _club("Q56084793", "A.S. Roma Women", ["Roma"])
    women["claims"]["P31"] = [{"mainsnak": {"datavalue": {"value": {"id": "Q28140340"}}}}]
    men = _club("Q2739", "AS Roma", ["Roma"])
    chosen = pick_entity("Roma", [women, men], kind="club")
    assert chosen is not None
    assert chosen["id"] == "Q2739"


def test_pick_entity_accepts_a_club_typed_as_a_mens_team() -> None:
    chelsea = _club("Q9616", "Chelsea F.C.", ["Chelsea"])
    chelsea["claims"]["P31"] = [{"mainsnak": {"datavalue": {"value": {"id": "Q103229495"}}}}]
    chosen = pick_entity("Chelsea", [chelsea], kind="club")
    assert chosen is not None
    assert chosen["id"] == "Q9616"


def test_pick_entity_uses_a_mul_alias_and_ignores_a_non_club() -> None:
    chosen = pick_entity(
        "PSG",
        [
            _club("Q1754874", "polysomnography", ["PSG"], football=False),
            {
                **_club("Q483020", "Paris Saint-Germain FC", ["Paris"]),
                "aliases": {
                    "en": [{"value": "Paris"}],
                    "mul": [{"value": "PSG"}],
                },
            },
        ],
        kind="club",
    )
    assert chosen is not None
    assert chosen["id"] == "Q483020"


def test_pick_entity_takes_the_first_exact_football_hit() -> None:
    chosen = pick_entity(
        "United",
        [
            _club("Q18656", "Manchester United F.C.", ["United"]),
            _club("Q18716", "Newcastle United F.C.", ["United"]),
        ],
        kind="club",
    )
    assert chosen is not None
    assert chosen["id"] == "Q18656"


def test_pick_entity_keeps_the_footballer_and_drops_the_given_name() -> None:
    chosen = pick_entity(
        "Rodri",
        [
            _player("Q20994118", "Rodri", ["Rodrigo"]),
            _player("Q4927979", "Rodrigo", [], football=False),
        ],
        kind="player",
    )
    assert chosen is not None
    assert chosen["id"] == "Q20994118"
