"""Small human-readable reports generated from structured results."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from gwas_postgwas.loci.locus_definition import LocusRecord
from gwas_postgwas.prioritisation.gene_scoring import CAUSALITY_LIMITATION, GenePriority


def write_report(
    path: str | Path,
    loci: Iterable[LocusRecord],
    priorities: Iterable[GenePriority],
) -> Path:
    locus_rows = list(loci)
    genes = list(priorities)
    lines = [
        "# GWAS post-GWAS report",
        "",
        CAUSALITY_LIMITATION,
        "",
        "## Loci",
        "",
        f"- Total loci: {len(locus_rows)}",
        f"- Genome-wide significant: {sum(x.locus_label == 'genome_wide_significant' for x in locus_rows)}",
        f"- Suggestive: {sum(x.locus_label == 'suggestive' for x in locus_rows)}",
        f"- Exploratory: {sum(x.locus_label == 'exploratory' for x in locus_rows)}",
        "",
        "## Candidate genes",
        "",
        "| Rank | Gene | Evidence tier | Supporting loci | Strongest lead p |",
        "|---:|---|---|---:|---:|",
    ]
    lines.extend(
        f"| {gene.rank} | {gene.gene_symbol} | {gene.evidence_tier} | "
        f"{gene.supporting_loci} | {gene.strongest_lead_p:.4g} |"
        for gene in genes
    )
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output
