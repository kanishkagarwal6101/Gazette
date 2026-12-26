"""Match a written name to one id in an alias table.

An exact alias wins. A short or ambiguous string stays unmatched, because
"United" and "City" belong to more than one club. Fuzzy matching is only
used when one candidate is clearly closer than the rest.
"""

import re
import unicodedata
from dataclasses import dataclass, field

from rapidfuzz import fuzz

_NON_WORD = re.compile(r"[^a-z0-9]+")
_JUNK = {"", "null", "none", "various", "n a"}
_FUZZY_MIN_LEN = 5
_FUZZY_MIN_SCORE = 90
_FUZZY_MIN_GAP = 5


def normalize(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value)
    stripped = "".join(ch for ch in folded if not unicodedata.combining(ch))
    return _NON_WORD.sub(" ", stripped.casefold()).strip()


def is_junk(value: str | None) -> bool:
    if value is None:
        return True
    return normalize(value) in _JUNK


@dataclass
class AliasIndex:
    """Normalized alias to the ids that use it, plus every alias of each id."""

    exact: dict[str, set[int]] = field(default_factory=dict)
    aliases_by_id: dict[int, list[str]] = field(default_factory=dict)

    def add(self, entity_id: int, alias: str) -> None:
        key = normalize(alias)
        if not key or key in _JUNK:
            return
        self.exact.setdefault(key, set()).add(entity_id)
        bucket = self.aliases_by_id.setdefault(entity_id, [])
        if key not in bucket:
            bucket.append(key)


def lookup(name: str | None, index: AliasIndex, *, fuzzy: bool = True) -> int | None:
    """Return the unique id for `name`, or None when the match is missing or ambiguous."""
    if is_junk(name):
        return None
    key = normalize(name or "")
    ids = index.exact.get(key, set())
    if len(ids) == 1:
        return next(iter(ids))
    if len(ids) > 1 or not fuzzy or len(key) < _FUZZY_MIN_LEN:
        return None

    scored: list[tuple[float, int]] = []
    for entity_id, aliases in index.aliases_by_id.items():
        best = max((fuzz.ratio(key, alias) for alias in aliases), default=0.0)
        scored.append((best, entity_id))
    scored.sort(reverse=True)
    if not scored or scored[0][0] < _FUZZY_MIN_SCORE:
        return None
    if len(scored) > 1 and scored[0][0] - scored[1][0] < _FUZZY_MIN_GAP:
        return None
    return scored[0][1]
