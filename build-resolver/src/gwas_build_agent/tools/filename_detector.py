from __future__ import annotations

import re
from pathlib import Path

from gwas_build_agent.models import Evidence

# Only recognised assembly tokens count as filename evidence, delimited by non-alphanumeric characters (or the
# name's ends). Any other number - e.g. "build_50" in "study_x_mixed_build_50_50.tsv" - is not a build.
# Legacy GRCh36 tokens map to OTHER (unsupported), as before.
KNOWN_TOKENS = {
    "grch37": "GRCh37", "hg19": "GRCh37", "b37": "GRCh37", "build37": "GRCh37", "ncbi37": "GRCh37",
    "grch38": "GRCh38", "hg38": "GRCh38", "b38": "GRCh38", "build38": "GRCh38", "ncbi38": "GRCh38",
    "grch36": "OTHER", "hg18": "OTHER", "b36": "OTHER", "build36": "OTHER", "ncbi36": "OTHER",
}
PATTERN = re.compile(
    r"(?i)(?<![a-z0-9])(grch[_\- ]?3[678]|hg(?:18|19|38)|ncbi[_\- ]?3[678]|build[_\- ]?3[678]|b3[678])(?![a-z0-9])"
)


def detect_filename(path: str | Path) -> list[Evidence]:
    name = Path(path).name
    for match in PATTERN.finditer(name):
        raw = match.group(1)
        normalized = KNOWN_TOKENS.get(re.sub(r"[_\- ]", "", raw.lower()))
        if normalized:
            return [Evidence(
                source="filename",
                field="name",
                value=name,
                normalized_build=normalized,
                strength="weak",
                details={"matched_text": raw},
            )]
    return []
