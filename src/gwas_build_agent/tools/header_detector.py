from __future__ import annotations

import re
from pathlib import Path

from gwas_build_agent.models import Evidence
from .build_normalizer import normalize_build
from .io_utils import open_text

PATTERN = re.compile(r"(?i)(?:genome[_\- ]?(?:assembly|build)|assembly|reference[_\- ]?genome|build)\s*[:=]\s*([^\s,;#]+)")
FREE_PATTERN = re.compile(r"(?i)\b(GRCh\s*\d+|hg\s*\d+|build[_\- ]?\d+)\b")


def detect_header(path: str | Path, max_lines: int = 100) -> tuple[list[Evidence], list[str]]:
    evidence: list[Evidence] = []
    warnings: list[str] = []
    try:
        with open_text(path) as handle:
            for idx, line in enumerate(handle):
                if idx >= max_lines:
                    break
                stripped = line.strip()
                # stop after first obvious data row; still inspect comments and first header lines
                if not stripped:
                    continue
                for pattern in (PATTERN, FREE_PATTERN):
                    match = pattern.search(stripped)
                    if match:
                        raw = match.group(1)
                        normalized = normalize_build(raw)
                        if normalized:
                            evidence.append(Evidence(
                                source="header",
                                field=f"line_{idx+1}",
                                value=raw,
                                normalized_build=normalized,
                                strength="strong",
                                details={"line": stripped[:500]},
                            ))
                            return evidence, warnings
    except Exception as exc:
        warnings.append(f"Could not inspect header: {exc}")
    return evidence, warnings
