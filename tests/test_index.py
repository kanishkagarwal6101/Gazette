import pytest
from sqlalchemy import select, text

from app.db import SessionLocal
from app.index.embed import embed_texts
from app.models import Claim


class _Response:
    def __init__(self, body: dict) -> None:
        self._body = body

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._body


def test_embed_texts_returns_vectors_in_input_order(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict = {}

    def fake_post(url: str, *, headers: dict, json: dict, timeout: int) -> _Response:
        captured["url"] = url
        captured["model"] = json["model"]
        captured["input"] = json["input"]
        return _Response(
            {
                "data": [
                    {"index": 1, "embedding": [0.2] * 1536},
                    {"index": 0, "embedding": [0.1] * 1536},
                ]
            }
        )

    monkeypatch.setattr("app.index.embed.httpx.post", fake_post)
    vectors = embed_texts(
        ["first claim", "second claim"],
        api_key="test-key",
        embedding_model="openai/text-embedding-3-small",
    )

    assert captured["model"] == "text-embedding-3-small"
    assert captured["input"] == ["first claim", "second claim"]
    assert vectors[0][0] == 0.1
    assert vectors[1][0] == 0.2
    assert len(vectors[0]) == 1536


@pytest.fixture
def session():
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
    except Exception as exc:
        pytest.skip(f"Postgres is not available: {exc}")
    try:
        yield db
    finally:
        db.rollback()
        db.close()


def test_claim_tsv_matches_a_word_from_claim_text(session) -> None:
    claim = session.scalar(
        select(Claim).where(Claim.extraction_version == "extract-v2").order_by(Claim.id)
    )
    if claim is None:
        pytest.skip("No extract-v2 claims are stored")

    matched = session.scalar(
        text(
            """
            SELECT tsv @@ plainto_tsquery('english', :query)
            FROM claims
            WHERE id = :claim_id
            """
        ),
        {"query": claim.claim_text, "claim_id": claim.id},
    )
    assert matched is True
