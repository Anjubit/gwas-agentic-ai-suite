from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable

import yaml

ALIASES = {
    "grch37": "GRCh37", "hg19": "GRCh37", "build37": "GRCh37", "b37": "GRCh37",
    "grch38": "GRCh38", "hg38": "GRCh38", "build38": "GRCh38", "b38": "GRCh38",
}

PATTERN = re.compile(r"(?i)(grch\s*3[78]|hg\s*(?:19|38)|build\s*3[78]|\bb3[78]\b)")

def _norm_token(token: str | None) -> str | None:
    if not token:
        return None
    compact = re.sub(r"[^a-zA-Z0-9]", "", str(token)).lower()
    return ALIASES.get(compact)


def _find_builds(text: str) -> set[str]:
    out: set[str] = set()
    for match in PATTERN.findall(text or ""):
        b = _norm_token(match)
        if b:
            out.add(b)
    return out


def _extract_metadata_build(study_config: str | Path | None) -> tuple[set[str], list[str]]:
    if not study_config:
        return set(), []
    with open(study_config, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    candidates: list[Any] = []
    if isinstance(data, dict):
        for key in ("genome_build", "genome_assembly", "build", "assembly"):
            if key in data:
                candidates.append(data[key])
        for container in ("study", "metadata"):
            sub = data.get(container)
            if isinstance(sub, dict):
                for key in ("genome_build", "genome_assembly", "build", "assembly"):
                    if key in sub:
                        candidates.append(sub[key])
    builds = {_norm_token(str(x)) for x in candidates}
    return {x for x in builds if x}, [str(x) for x in candidates]


def _extract_header_build(input_path: str | Path, max_lines: int = 100) -> set[str]:
    builds: set[str] = set()
    opener = open
    path = Path(input_path)
    if path.suffix == ".gz":
        import gzip
        opener = gzip.open
    with opener(path, "rt", encoding="utf-8", errors="replace") as fh:
        for idx, line in enumerate(fh):
            if idx >= max_lines:
                break
            stripped = line.strip()
            if stripped.startswith("#") or any(k in stripped.lower() for k in ("genome_build", "genome assembly", "assembly", "build")):
                builds |= _find_builds(stripped)
            elif idx > 10:
                break
    return builds


def _extract_filename_build(input_path: str | Path) -> set[str]:
    return _find_builds(Path(input_path).name)


def resolve_build(input_path: str | Path, study_config: str | Path | None = None) -> dict[str, Any]:
    meta, raw_meta = _extract_metadata_build(study_config)
    header = _extract_header_build(input_path)
    filename = _extract_filename_build(input_path)
    evidence = [
        {"source": "study_metadata", "builds": sorted(meta), "raw": raw_meta},
        {"source": "header", "builds": sorted(header)},
        {"source": "filename", "builds": sorted(filename)},
    ]
    if len(meta) > 1 or len(header) > 1:
        return {"status": "CONFLICT", "genome_build": None, "confidence": "NONE", "method": "trusted_evidence", "evidence": evidence}
    if meta:
        b = next(iter(meta))
        if header and b not in header:
            return {"status": "CONFLICT", "genome_build": None, "confidence": "NONE", "method": "metadata_vs_header", "evidence": evidence}
        return {"status": "RESOLVED", "genome_build": b, "confidence": "HIGH", "method": "study_metadata", "evidence": evidence}
    if header:
        b = next(iter(header))
        return {"status": "RESOLVED", "genome_build": b, "confidence": "HIGH", "method": "header", "evidence": evidence}
    if len(filename) == 1:
        return {"status": "RESOLVED", "genome_build": next(iter(filename)), "confidence": "LOW", "method": "filename", "evidence": evidence}
    if len(filename) > 1:
        return {"status": "AMBIGUOUS", "genome_build": None, "confidence": "NONE", "method": "filename", "evidence": evidence}
    return {"status": "UNKNOWN", "genome_build": None, "confidence": "NONE", "method": "none", "evidence": evidence}


def resolve_for_current_runner(input_path: str | Path, study_config: str | Path | None = None,
                               controlled_validation_assume_grch37: bool = False) -> dict[str, Any]:
    result = resolve_build(input_path, study_config)
    if result["status"] == "RESOLVED" and result["genome_build"] == "GRCh37":
        result["runner_supported"] = True
        return result
    if result["status"] == "RESOLVED" and result["genome_build"] == "GRCh38":
        result["status"] = "UNSUPPORTED_FOR_RUNNER"
        result["runner_supported"] = False
        result["reason"] = "Current canonical runner requires GRCh37 source input."
        return result
    if controlled_validation_assume_grch37 and result["status"] == "UNKNOWN":
        result.update({
            "status": "RESOLVED",
            "genome_build": "GRCh37",
            "confidence": "CONTROLLED_ASSUMPTION",
            "method": "controlled_validation_override",
            "runner_supported": True,
            "warning": "Use only for a controlled fixture whose GRCh37 interpretation is already validated.",
        })
        return result
    result["runner_supported"] = False
    return result
