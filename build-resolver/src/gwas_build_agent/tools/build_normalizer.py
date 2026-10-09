from __future__ import annotations

import re

GRCH37_ALIASES = {
    "grch37", "hg19", "build37", "build 37", "b37", "37", "grch 37"
}
GRCH38_ALIASES = {
    "grch38", "hg38", "build38", "build 38", "b38", "38", "grch 38"
}

_BUILD_PATTERN = re.compile(r"(?i)\b(?:grch\s*|hg\s*|build\s*|b)?(3[4-9])\b")


def normalize_build(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    canonical = re.sub(r"[_\-]+", " ", text.lower()).strip()
    compact = canonical.replace(" ", "")
    if canonical in GRCH37_ALIASES or compact in {a.replace(" ", "") for a in GRCH37_ALIASES}:
        return "GRCh37"
    if canonical in GRCH38_ALIASES or compact in {a.replace(" ", "") for a in GRCH38_ALIASES}:
        return "GRCh38"
    match = _BUILD_PATTERN.search(canonical)
    if match:
        number = match.group(1)
        if number == "37":
            return "GRCh37"
        if number == "38":
            return "GRCh38"
        return "OTHER"
    if any(token in compact for token in ("grch", "hg", "build")):
        return "OTHER"
    return None
