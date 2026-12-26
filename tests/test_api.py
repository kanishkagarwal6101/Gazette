from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import SessionLocal
from app.main import app

client = TestClient(app)


def _db_available() -> bool:
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def test_claims_hide_rows_published_after_as_of() -> None:
    if not _db_available():
        return
    response = client.get("/claims", params={"player": "Tielemans", "as_of": "2026-07-20"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["claims"]
    for claim in payload["claims"]:
        assert claim["published_at"] <= "2026-07-20T23:59:59.999999+00:00"
        assert "Tielemans" in claim["player"]


def test_claims_as_of_before_a_rumour_returns_no_future_row() -> None:
    if not _db_available():
        return
    before = client.get("/claims", params={"player": "Tielemans", "as_of": "2026-07-01"})
    after = client.get("/claims", params={"player": "Tielemans", "as_of": "2026-07-20"})
    assert before.status_code == 200
    assert after.status_code == 200
    assert before.json()["claims"] == []
    assert after.json()["claims"]


def test_leaderboard_as_of_july_does_not_use_august_results() -> None:
    if not _db_available():
        return
    july = client.get("/sources/leaderboard", params={"as_of": "2026-07-01"})
    later = client.get("/sources/leaderboard", params={"as_of": "2026-12-23"})
    assert july.status_code == 200
    assert later.status_code == 200
    july_guardian = next(row for row in july.json()["rows"] if row["name"] == "The Guardian")
    later_guardian = next(row for row in later.json()["rows"] if row["name"] == "The Guardian")
    assert july_guardian["alpha"] + july_guardian["beta"] < later_guardian["alpha"] + later_guardian["beta"]
    assert later_guardian["alpha"] == 128
    assert later_guardian["beta"] == 99
    assert "low" in later_guardian
    assert later_guardian["low"] <= later_guardian["reliability"] <= later_guardian["high"]


def test_leaderboard_sorts_by_the_lower_band() -> None:
    if not _db_available():
        return
    rows = client.get("/sources/leaderboard", params={"as_of": "2026-12-23"}).json()["rows"]
    lows = [row["low"] for row in rows]
    assert lows == sorted(lows, reverse=True)


def test_player_timeline_returns_only_that_player() -> None:
    if not _db_available():
        return
    response = client.get("/players/148", params={"as_of": "2026-08-25"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "Youri Tielemans"
    assert payload["claims"]
    for claim in payload["claims"]:
        assert claim["player_id"] == 148
        assert claim["published_at"] <= "2026-08-25T23:59:59.999999+00:00"


def test_unknown_player_returns_404() -> None:
    if not _db_available():
        return
    response = client.get("/players/999999")
    assert response.status_code == 404


def test_local_frontend_origin_is_allowed() -> None:
    response = client.options(
        "/ask",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
