from datetime import timedelta

import pytest
from sqlalchemy import select, text

from app.chunk.split import article_text, chunk_text
from app.db import SessionLocal
from app.models import ArticleChunk
from app.retrieval.chunks import keyword_search, retrieve_chunks, vector_search


def test_short_text_is_one_chunk() -> None:
    chunks = chunk_text("United have opened talks over a move.", size=8, overlap=2)
    assert len(chunks) == 1
    assert chunks[0].token_count == 7
    assert chunks[0].text == "United have opened talks over a move."


def test_neighbouring_chunks_share_the_overlap() -> None:
    words = [f"w{i}" for i in range(10)]
    chunks = chunk_text(" ".join(words), size=6, overlap=2)
    assert [chunk.token_count for chunk in chunks] == [6, 6]
    assert chunks[0].text.split()[-2:] == chunks[1].text.split()[:2]
    assert chunks[1].text.split()[-2:] == ["w8", "w9"]


def test_overlap_must_be_smaller_than_size() -> None:
    with pytest.raises(ValueError, match="overlap"):
        chunk_text("one two three", size=4, overlap=4)


def test_rss_article_text_uses_title_and_summary() -> None:
    text_value = article_text(
        title="Papers: United linked with midfielder",
        summary="The gossip column round-up.",
        body=None,
    )
    assert "Papers: United linked with midfielder" in text_value
    assert "gossip column" in text_value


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


def _indexed_chunk(session) -> ArticleChunk:
    chunk = session.scalar(
        select(ArticleChunk)
        .where(ArticleChunk.embedding.is_not(None), ArticleChunk.size == 512)
        .order_by(ArticleChunk.id)
    )
    if chunk is None:
        pytest.skip("No indexed article chunks are stored")
    return chunk


def test_chunk_tsv_matches_a_word_from_chunk_text(session) -> None:
    chunk = _indexed_chunk(session)
    matched = session.scalar(
        text(
            """
            SELECT tsv @@ plainto_tsquery('english', :query)
            FROM article_chunks
            WHERE id = :chunk_id
            """
        ),
        {"query": chunk.text, "chunk_id": chunk.id},
    )
    assert matched is True


def test_chunk_search_hides_a_chunk_the_day_before_it_was_published(session) -> None:
    chunk = _indexed_chunk(session)
    day_before = chunk.published_at - timedelta(days=1)

    hidden_keyword = keyword_search(session, chunk.text, as_of=day_before)
    visible_keyword = keyword_search(session, chunk.text, as_of=chunk.published_at)
    hidden_vector = vector_search(session, chunk.embedding, as_of=day_before)
    visible_vector = vector_search(session, chunk.embedding, as_of=chunk.published_at)

    assert chunk.id not in hidden_keyword
    assert chunk.id in visible_keyword
    assert chunk.id not in hidden_vector
    assert visible_vector[0] == chunk.id


def test_hybrid_chunk_retrieval_returns_no_chunk_newer_than_as_of(session) -> None:
    chunk = _indexed_chunk(session)
    hits = retrieve_chunks(
        session,
        chunk.text[:200],
        as_of=chunk.published_at,
        query_vector=chunk.embedding,
        limit=10,
    )
    assert hits
    assert all(hit.published_at <= chunk.published_at for hit in hits)
    assert chunk.id in {hit.id for hit in hits}
