from app.journalists.parse import parse_bylines


def test_parse_bylines_keeps_the_first_writer_and_drops_the_place() -> None:
    assert parse_bylines("Jane Doe in London") == ["Jane Doe"]


def test_parse_bylines_splits_coauthors() -> None:
    assert parse_bylines("Jane Doe and John Smith") == ["Jane Doe", "John Smith"]
    assert parse_bylines("Jane Doe, John Smith and Jane Roe in Manchester") == [
        "Jane Doe",
        "John Smith",
        "Jane Roe",
    ]


def test_parse_bylines_skips_an_empty_or_agency_line() -> None:
    assert parse_bylines(None) == []
    assert parse_bylines("PA Media") == []
    assert parse_bylines("Guardian sport") == []
    assert parse_bylines("Will Unwin (now)") == ["Will Unwin"]
    assert parse_bylines("Sarah Rendell (now") == ["Sarah Rendell"]
    assert parse_bylines("John Brewin; David Tindall") == ["John Brewin", "David Tindall"]
    assert parse_bylines("Exclusive by Tom Garry") == ["Tom Garry"]
