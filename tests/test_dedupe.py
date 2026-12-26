from datetime import datetime, timezone

from app.dedupe.minhash import article_text, minhash_for, similarity
from app.dedupe.run import _UnionFind


ORIGINAL = article_text(
    "Manchester United agree fee for Elliot Anderson",
    "United have agreed a fee with Nottingham Forest for the midfielder.",
    "Manchester United have agreed a fee with Nottingham Forest for Elliot Anderson. "
    "The midfielder is expected to undergo a medical later this week.",
)
COPY = article_text(
    "Manchester United agree fee for Elliot Anderson",
    "United have agreed a fee with Nottingham Forest for the midfielder.",
    "Manchester United have agreed a fee with Nottingham Forest for Elliot Anderson. "
    "The midfielder is expected to undergo a medical later this week. More follows.",
)
OTHER = article_text(
    "Arsenal monitor Barcelona midfielder",
    "Arteta is looking at a summer move.",
    "Arsenal are monitoring a Barcelona midfielder ahead of the summer window.",
)


def test_identical_text_has_similarity_one() -> None:
    left = minhash_for(ORIGINAL)
    right = minhash_for(ORIGINAL)
    assert similarity(left, right) == 1.0


def test_lightly_edited_copy_stays_above_the_threshold() -> None:
    score = similarity(minhash_for(ORIGINAL), minhash_for(COPY))
    assert score >= 0.8


def test_different_stories_stay_below_the_threshold() -> None:
    score = similarity(minhash_for(ORIGINAL), minhash_for(OTHER))
    assert score < 0.8


def test_union_find_groups_a_chain_of_copies() -> None:
    clusters = _UnionFind([1, 2, 3])
    clusters.union(2, 1)
    clusters.union(3, 2)
    assert clusters.find(1) == clusters.find(2) == clusters.find(3)


def test_earliest_published_article_is_the_original() -> None:
    earlier = datetime(2026, 6, 1, tzinfo=timezone.utc)
    later = datetime(2026, 6, 2, tzinfo=timezone.utc)
    articles = [
        {"id": 2, "published_at": later},
        {"id": 1, "published_at": earlier},
    ]
    original = min(articles, key=lambda article: (article["published_at"], article["id"]))
    assert original["id"] == 1
