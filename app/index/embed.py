"""Embed claim text with the configured OpenAI embedding model."""

import httpx

from app.extraction.extract import model_name
from app.index.vector import EMBEDDING_DIM

OPENAI_URL = "https://api.openai.com/v1/embeddings"


def embed_texts(
    texts: list[str],
    *,
    api_key: str,
    embedding_model: str,
) -> list[list[float]]:
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")
    if not texts:
        return []

    response = httpx.post(
        OPENAI_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={"model": model_name(embedding_model), "input": texts},
        timeout=60,
    )
    response.raise_for_status()
    rows = sorted(response.json()["data"], key=lambda row: row["index"])
    vectors = [row["embedding"] for row in rows]
    if len(vectors) != len(texts):
        raise RuntimeError("Embedding API returned the wrong number of vectors")
    for vector in vectors:
        if len(vector) != EMBEDDING_DIM:
            raise RuntimeError(f"Expected {EMBEDDING_DIM} dimensions, got {len(vector)}")
    return vectors
