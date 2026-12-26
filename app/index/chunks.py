"""Write embeddings onto article chunks that do not have one yet.

`tsv` is a generated column, so Postgres fills it from `text`.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.index.claims import BATCH_SIZE
from app.index.embed import embed_texts
from app.models import ArticleChunk


def index_chunks(
    session: Session,
    *,
    api_key: str,
    embedding_model: str,
    batch_size: int = BATCH_SIZE,
) -> int:
    chunks = list(
        session.scalars(
            select(ArticleChunk)
            .where(ArticleChunk.embedding.is_(None))
            .order_by(ArticleChunk.id)
        )
    )
    written = 0
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        vectors = embed_texts(
            [chunk.text for chunk in batch],
            api_key=api_key,
            embedding_model=embedding_model,
        )
        for chunk, vector in zip(batch, vectors, strict=True):
            chunk.embedding = vector
        session.commit()
        written += len(batch)
        print(f"embedded {written}/{len(chunks)}")
    return written
