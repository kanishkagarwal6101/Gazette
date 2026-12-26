"""MinHash signatures for near-duplicate article text.

The signature is built from word 3-shingles of title, summary, and body.
Two articles are near-duplicates when the estimated Jaccard similarity of
those shingle sets is at least the threshold.
"""

import re

import numpy as np
from datasketch import MinHash

NUM_PERM = 128
THRESHOLD = 0.8
SHINGLE_SIZE = 3
_NON_WORD = re.compile(r"[^a-z0-9]+")


def article_text(title: str, summary: str | None, body: str | None) -> str:
    return "\n".join(part for part in (title, summary or "", body or "") if part)


def shingles(text: str, *, size: int = SHINGLE_SIZE) -> set[str]:
    words = [word for word in _NON_WORD.split(text.casefold()) if word]
    if not words:
        return set()
    if len(words) < size:
        return {" ".join(words)}
    return {" ".join(words[i : i + size]) for i in range(len(words) - size + 1)}


def minhash_for(text: str, *, num_perm: int = NUM_PERM) -> MinHash:
    signature = MinHash(num_perm=num_perm)
    for shingle in shingles(text):
        signature.update(shingle.encode("utf-8"))
    return signature


def signature_bytes(signature: MinHash) -> bytes:
    return signature.hashvalues.astype("uint64").tobytes()


def minhash_from_bytes(payload: bytes, *, num_perm: int = NUM_PERM) -> MinHash:
    signature = MinHash(num_perm=num_perm)
    signature.hashvalues = np.frombuffer(payload, dtype="uint64").copy()
    return signature


def similarity(left: MinHash, right: MinHash) -> float:
    return float(left.jaccard(right))
