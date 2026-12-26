"""Write embeddings onto claims that do not have one yet.

`tsv` is a generated column, so Postgres fills it from `claim_text`.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.index.embed import embed_texts
from app.models import Claim

BATCH_SIZE = 64


def index_claims(
    session: Session,
    *,
    api_key: str,
    embedding_model: str,
    extraction_version: str = "extract-v2",
    batch_size: int = BATCH_SIZE,
) -> int:
    claims = list(
        session.scalars(
            select(Claim)
            .where(
                Claim.extraction_version == extraction_version,
                Claim.embedding.is_(None),
            )
            .order_by(Claim.id)
        )
    )
    written = 0
    for start in range(0, len(claims), batch_size):
        batch = claims[start : start + batch_size]
        vectors = embed_texts(
            [claim.claim_text for claim in batch],
            api_key=api_key,
            embedding_model=embedding_model,
        )
        for claim, vector in zip(batch, vectors, strict=True):
            claim.embedding = vector
        session.commit()
        written += len(batch)
        print(f"embedded {written}/{len(claims)}")
    return written
