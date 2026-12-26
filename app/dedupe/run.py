"""Find near-duplicate articles and point each copy at the earliest original."""

from dataclasses import dataclass, field

from datasketch import MinHashLSH
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.dedupe.minhash import (
    NUM_PERM,
    THRESHOLD,
    article_text,
    minhash_for,
    signature_bytes,
    similarity,
)
from app.models import Article


@dataclass
class DedupeStats:
    articles: int = 0
    duplicates: int = 0
    pairs: list[dict] = field(default_factory=list)


class _UnionFind:
    def __init__(self, ids: list[int]) -> None:
        self.parent = {item_id: item_id for item_id in ids}

    def find(self, item_id: int) -> int:
        while self.parent[item_id] != item_id:
            self.parent[item_id] = self.parent[self.parent[item_id]]
            item_id = self.parent[item_id]
        return item_id

    def union(self, left: int, right: int) -> None:
        root_left, root_right = self.find(left), self.find(right)
        if root_left != root_right:
            self.parent[root_right] = root_left


def dedupe_articles(
    session: Session,
    *,
    threshold: float = THRESHOLD,
    num_perm: int = NUM_PERM,
) -> DedupeStats:
    articles = list(session.scalars(select(Article).order_by(Article.published_at, Article.id)))
    stats = DedupeStats(articles=len(articles))
    signatures = {}
    lsh = MinHashLSH(threshold=threshold, num_perm=num_perm)
    clusters = _UnionFind([article.id for article in articles])

    for article in articles:
        text = article_text(article.title, article.summary, article.body)
        signature = minhash_for(text, num_perm=num_perm)
        signatures[article.id] = signature
        article.minhash_sig = signature_bytes(signature)
        article.duplicate_of = None
        for other_id in lsh.query(signature):
            score = similarity(signature, signatures[other_id])
            if score >= threshold:
                clusters.union(article.id, other_id)
                stats.pairs.append(
                    {
                        "article_id": article.id,
                        "other_id": other_id,
                        "jaccard": round(score, 4),
                    }
                )
        lsh.insert(article.id, signature)

    by_id = {article.id: article for article in articles}
    members: dict[int, list[Article]] = {}
    for article in articles:
        members.setdefault(clusters.find(article.id), []).append(article)

    for group in members.values():
        original = min(group, key=lambda article: (article.published_at, article.id))
        for article in group:
            if article.id != original.id:
                article.duplicate_of = original.id
                stats.duplicates += 1

    session.flush()
    return stats
