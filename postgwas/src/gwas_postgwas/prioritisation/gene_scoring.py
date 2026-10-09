"""Deterministic, non-probabilistic evidence-tier gene prioritisation."""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

from gwas_postgwas.annotation.gene_mapping import GeneEvidence
from gwas_postgwas.prioritisation.evidence import TIER_NAMES, tier_for_method


CAUSALITY_LIMITATION = (
    "Gene prioritisation ranks candidate genes by available evidence. "
    "It does not establish that a gene is causal."
)


@dataclass(frozen=True)
class GenePriority:
    gene_id: str
    gene_symbol: str
    rank: int
    evidence_tier: str
    evidence_summary: str
    supporting_loci: int
    strongest_lead_p: float
    minimum_distance_bp: int
    coding_evidence: bool
    overlap_evidence: bool
    nearest_evidence: bool
    proximity_evidence: bool
    limitations: str

    def to_dict(self) -> dict:
        return asdict(self)


def prioritise_genes(records: Iterable[GeneEvidence]) -> list[GenePriority]:
    grouped: dict[str, list[GeneEvidence]] = {}
    for record in records:
        grouped.setdefault(record.gene_id, []).append(record)

    unranked: list[dict] = []
    for gene_id, evidence in grouped.items():
        methods = {item.mapping_method for item in evidence}
        best_tier = min(tier_for_method(method) for method in methods)
        loci = {item.locus_id for item in evidence}
        strongest_p = min(item.lead_p for item in evidence)
        minimum_distance = min(item.distance_bp for item in evidence)
        symbols = sorted({item.gene_symbol for item in evidence if item.gene_symbol})
        summary = "; ".join(
            f"{method}:{sum(item.mapping_method == method for item in evidence)}"
            for method in ("coding_consequence", "overlap", "nearest", "proximity")
            if method in methods
        )
        unranked.append(
            {
                "gene_id": gene_id,
                "gene_symbol": symbols[0] if symbols else gene_id,
                "tier": best_tier,
                "evidence_summary": summary,
                "supporting_loci": len(loci),
                "strongest_lead_p": strongest_p,
                "minimum_distance_bp": minimum_distance,
                "coding_evidence": "coding_consequence" in methods,
                "overlap_evidence": "overlap" in methods,
                "nearest_evidence": "nearest" in methods,
                "proximity_evidence": "proximity" in methods,
            }
        )

    ordered = sorted(
        unranked,
        key=lambda item: (
            item["tier"],
            -item["supporting_loci"],
            item["strongest_lead_p"],
            item["minimum_distance_bp"],
            item["gene_id"],
        ),
    )
    return [
        GenePriority(
            gene_id=item["gene_id"],
            gene_symbol=item["gene_symbol"],
            rank=index,
            evidence_tier=TIER_NAMES[item["tier"]],
            evidence_summary=item["evidence_summary"],
            supporting_loci=item["supporting_loci"],
            strongest_lead_p=item["strongest_lead_p"],
            minimum_distance_bp=item["minimum_distance_bp"],
            coding_evidence=item["coding_evidence"],
            overlap_evidence=item["overlap_evidence"],
            nearest_evidence=item["nearest_evidence"],
            proximity_evidence=item["proximity_evidence"],
            limitations=CAUSALITY_LIMITATION,
        )
        for index, item in enumerate(ordered, start=1)
    ]


def write_priorities(records: Iterable[GenePriority], path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fields = [field.name for field in GenePriority.__dataclass_fields__.values()]
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for record in records:
            writer.writerow(asdict(record))
    return output

