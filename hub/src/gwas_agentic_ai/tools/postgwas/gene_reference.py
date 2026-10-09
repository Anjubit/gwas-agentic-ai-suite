"""Deterministic GTF -> gene-interval table for positional gene mapping (gwas_postgwas gene_reference format).

Output columns: gene_id, gene_symbol, biotype, chromosome, start, end. Coordinates are copied unchanged from the GTF
(1-based, closed), the convention gwas_postgwas.annotation.gene_mapping uses. Chromosome names are kept as written
in the GTF (Ensembl GRCh37: 1..22, X, Y, MT), matching the harmonised summary statistics and the LD panel. Genes on
other contigs (unplaced GL scaffolds) are excluded and counted by reason; nothing is dropped silently. Malformed
lines and duplicate gene IDs fail closed.
"""

from __future__ import annotations

import gzip
import hashlib
import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .errors import PostGWASInputError

CONVERTER_ID = "gwas_agentic_ai.gene_reference_from_gtf"
CONVERTER_VERSION = "1.0.0"
COLUMNS = ("gene_id", "gene_symbol", "biotype", "chromosome", "start", "end")
PRIMARY_CHROMOSOMES = tuple([str(n) for n in range(1, 23)] + ["X", "Y", "MT"])
_ORDER = {name: index for index, name in enumerate(PRIMARY_CHROMOSOMES)}
_ATTRIBUTE = re.compile(r'\s*([A-Za-z_][A-Za-z0-9_]*)\s+"([^"]*)"\s*')


def _attributes(text: str, line_number: int) -> dict[str, str]:
    values: dict[str, str] = {}
    for part in text.strip().rstrip(";").split(";"):
        if not part.strip():
            continue
        match = _ATTRIBUTE.fullmatch(part)
        if not match:
            raise PostGWASInputError(f"GTF line {line_number}: malformed attribute {part.strip()!r}")
        values.setdefault(match.group(1), match.group(2))
    return values


def gene_intervals(lines: Iterable[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Pure conversion of GTF text lines into sorted gene records plus a counting report."""
    records: list[dict[str, Any]] = []
    excluded: Counter[str] = Counter()
    seen: set[str] = set()
    gene_lines = 0
    for line_number, line in enumerate(lines, start=1):
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.rstrip("\n").split("\t")
        if len(fields) != 9:
            raise PostGWASInputError(f"GTF line {line_number}: expected 9 tab-separated fields, got {len(fields)}")
        chromosome, _, feature, start_text, end_text, _, strand, _, attribute_text = fields
        if feature != "gene":
            continue
        gene_lines += 1
        if not (start_text.isdigit() and end_text.isdigit()):
            raise PostGWASInputError(f"GTF line {line_number}: non-integer coordinates {start_text!r}-{end_text!r}")
        start, end = int(start_text), int(end_text)
        if start < 1 or end < start:
            raise PostGWASInputError(f"GTF line {line_number}: invalid interval {start}-{end}")
        if strand not in {"+", "-"}:
            raise PostGWASInputError(f"GTF line {line_number}: invalid strand {strand!r}")
        attributes = _attributes(attribute_text, line_number)
        gene_id = attributes.get("gene_id", "")
        if not gene_id:
            raise PostGWASInputError(f"GTF line {line_number}: gene record without gene_id")
        if gene_id in seen:
            raise PostGWASInputError(f"GTF line {line_number}: duplicate gene_id {gene_id}")
        seen.add(gene_id)
        if chromosome not in _ORDER:
            excluded["non_primary_contig"] += 1
            continue
        records.append({"gene_id": gene_id, "gene_symbol": attributes.get("gene_name", ""),
                        "biotype": attributes.get("gene_biotype", ""), "chromosome": chromosome,
                        "start": start, "end": end})
    records.sort(key=lambda r: (_ORDER[r["chromosome"]], r["start"], r["end"], r["gene_id"]))
    report = {
        "gene_records": gene_lines, "written": len(records), "excluded_by_reason": dict(excluded),
        "missing_symbol": sum(1 for r in records if not r["gene_symbol"]),
        "missing_biotype": sum(1 for r in records if not r["biotype"]),
        "by_chromosome": {c: n for c in PRIMARY_CHROMOSOMES if (n := sum(1 for r in records if r["chromosome"] == c))},
        "by_biotype": dict(sorted(Counter(r["biotype"] for r in records).items())),
    }
    if report["written"] + sum(excluded.values()) != gene_lines:
        raise PostGWASInputError("gene counts do not reconcile")
    return records, report


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_gene_reference(gtf_path: Path, out_path: Path) -> dict[str, Any]:
    """Convert a (gzipped) GTF into the gene-interval TSV; returns the report with input/output SHA256."""
    opener = gzip.open if str(gtf_path).endswith(".gz") else open
    with opener(gtf_path, "rt", encoding="utf-8") as handle:
        records, report = gene_intervals(handle)
    with out_path.open("w", encoding="utf-8", newline="") as handle:
        handle.write("\t".join(COLUMNS) + "\n")
        for record in records:
            handle.write("\t".join(str(record[column]) for column in COLUMNS) + "\n")
    return {"converter": CONVERTER_ID, "converter_version": CONVERTER_VERSION, "source": gtf_path.name,
            "source_sha256": _sha256(gtf_path), "output": out_path.name, "output_sha256": _sha256(out_path),
            "output_size_bytes": out_path.stat().st_size, "coordinates": "1-based closed, copied from the GTF",
            **report}
