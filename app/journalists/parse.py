"""Split a Guardian byline into writer names.

The first named writer is the journalist stored on the article. Later names
are kept as journalist rows so a co-author is not lost, even though the
current reliability rebuild scores the article's journalist_id.
"""

import re

_PLACE = re.compile(r"\s+(?:in|at)\s+.+$", re.IGNORECASE)
_PREFIX = re.compile(r"^(?:exclusive\s+)?(?:by)\s+", re.IGNORECASE)
_NOTE = re.compile(r"\s*\([^)]*\)?\s*")
_SKIP = {
    "guardian sport",
    "the guardian",
    "reuters",
    "associated press",
    "pa media",
    "press association",
    "staff writers",
    "agencies",
    "agency",
}


def parse_bylines(byline: str | None) -> list[str]:
    if not byline:
        return []
    text = _PREFIX.sub("", byline.strip())
    if not text:
        return []
    parts = re.split(r"\s*,\s*|\s*;\s*|\s+and\s+", text, flags=re.IGNORECASE)
    names: list[str] = []
    seen: set[str] = set()
    for part in parts:
        name = _NOTE.sub(" ", part)
        name = _PLACE.sub("", name).strip(" .")
        key = name.casefold()
        if not name or key in _SKIP or key in seen:
            continue
        seen.add(key)
        names.append(name)
    return names
