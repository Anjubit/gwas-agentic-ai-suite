from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from .io_utils import open_text


ALIASES = {
    # Prefer rsID columns over compound variant_id/SNPID fields when both exist,
    # because reference-backed inference queries rsID-coordinate mappings.
    "variant_id": (
        "rsid", "rs_id", "snp", "variant_id", "markername", "marker", "id", "snpid"
    ),
    "chromosome": ("chromosome", "chr", "chrom", "chromosome_name", "#chrom"),
    "position": (
        "base_pair_location", "position", "pos", "bp", "base_pair_position",
        "bp_position"
    ),
    "effect_allele": (
        "effect_allele", "ea", "a1", "allele1", "alt", "tested_allele"
    ),
    "other_allele": (
        "other_allele", "nea", "a2", "non_effect_allele", "allele2", "ref"
    ),
}


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9#]+", "_", name.strip().lower()).strip("_")


@dataclass(frozen=True)
class DetectedColumns:
    delimiter: str
    columns: list[str]
    mapping: dict[str, str]


def detect_columns(path: str | Path, max_preamble: int = 100) -> DetectedColumns:
    with open_text(path) as handle:
        candidates: list[str] = []
        for _ in range(max_preamble):
            line = handle.readline()
            if not line:
                break
            s = line.strip("\n\r")
            if not s or s.lstrip().startswith("##"):
                continue
            if s.lstrip().startswith("#") and "\t" not in s and "," not in s:
                continue
            candidates.append(s.lstrip("#"))
            if len(candidates) >= 5:
                break
    if not candidates:
        raise ValueError("No tabular header found")

    header = candidates[0]
    delimiter = "\t" if "\t" in header else "," if "," in header else None
    if delimiter is None:
        fields = re.split(r"\s+", header.strip())
        delimiter = "whitespace"
    else:
        fields = next(csv.reader([header], delimiter=delimiter))
    normalized_fields: dict[str, str] = {}
    for field in fields:
        normalized_fields.setdefault(_norm(field), field)
    mapping: dict[str, str] = {}
    for semantic, aliases in ALIASES.items():
        for alias in aliases:
            if alias in normalized_fields:
                mapping[semantic] = normalized_fields[alias]
                break
    return DetectedColumns(delimiter=delimiter, columns=fields, mapping=mapping)
