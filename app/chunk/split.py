"""Split article text into overlapping token windows.

A token here is a whitespace-separated span. That keeps chunking free of a
new tokenizer dependency. Size and overlap stay configurable so the later
claims-vs-chunks eval can try 256, 512, and 1024.
"""

import re
from dataclasses import dataclass

DEFAULT_SIZE = 512
DEFAULT_OVERLAP = 64
TOKEN = re.compile(r"\S+")


@dataclass(frozen=True)
class TextChunk:
    index: int
    text: str
    token_count: int


def article_text(*, title: str, summary: str | None, body: str | None) -> str:
    """Join the stored fields. RSS rows have no body, so title and summary remain."""
    parts = [title.strip()]
    if summary and summary.strip():
        parts.append(summary.strip())
    if body and body.strip():
        parts.append(body.strip())
    return "\n\n".join(part for part in parts if part)


def chunk_text(
    text: str,
    *,
    size: int = DEFAULT_SIZE,
    overlap: int = DEFAULT_OVERLAP,
) -> list[TextChunk]:
    if size < 1:
        raise ValueError("size must be at least 1")
    if overlap < 0:
        raise ValueError("overlap must be >= 0")
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")

    spans = [(match.start(), match.end()) for match in TOKEN.finditer(text)]
    if not spans:
        return []

    chunks: list[TextChunk] = []
    start = 0
    index = 0
    step = size - overlap
    while start < len(spans):
        end = min(start + size, len(spans))
        piece = text[spans[start][0] : spans[end - 1][1]]
        chunks.append(TextChunk(index=index, text=piece, token_count=end - start))
        if end == len(spans):
            break
        start += step
        index += 1
    return chunks
