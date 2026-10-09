"""Build-matched VEP and positional variant-to-gene evidence mapping."""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

from gwas_postgwas.annotation.vep import VEPAnnotation
from gwas_postgwas.exceptions import AnnotationError
from gwas_postgwas.loci.clumping import require_matching_builds
from gwas_postgwas.loci.locus_definition import LocusRecord


@dataclass(frozen=True)
class GeneInterval:
    gene_id: str
    gene_symbol: str
    chromosome: str
    start: int
    end: int
    genome_build: str


@dataclass(frozen=True)
class GeneEvidence:
    locus_id: str
    lead_variant: str
    lead_p: float
    variant_id: str
    gene_id: str
    gene_symbol: str
    mapping_method: str
    distance_bp: int
    consequence: str
    genome_build: str
    source: str
    evidence_strength: str

    def to_dict(self) -> dict:
        return asdict(self)


def interval_distance(position: int, start: int, end: int) -> int:
    if start <= position <= end:
        return 0
    if position < start:
        return start - position
    return position - end


def read_gene_intervals(path: str | Path, genome_build: str) -> list[GeneInterval]:
    input_path = Path(path)
    with input_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        required = {"gene_id", "gene_symbol", "chromosome", "start", "end"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise AnnotationError("Gene reference requires gene_id/gene_symbol/chromosome/start/end")
        records: list[GeneInterval] = []
        for line_number, row in enumerate(reader, start=2):
            try:
                start = int(row["start"])
                end = int(row["end"])
                if start <= 0 or end < start:
                    raise ValueError("invalid interval")
                records.append(
                    GeneInterval(
                        gene_id=row["gene_id"].strip(),
                        gene_symbol=row["gene_symbol"].strip() or row["gene_id"].strip(),
                        chromosome=row["chromosome"].removeprefix("chr"),
                        start=start,
                        end=end,
                        genome_build=genome_build,
                    )
                )
                if not records[-1].gene_id:
                    raise ValueError("gene_id is empty")
            except (KeyError, ValueError) as exc:
                raise AnnotationError(f"Malformed gene-reference row {line_number}") from exc
    return records


def _positional_evidence(
    locus: LocusRecord,
    variant_id: str,
    chromosome: str,
    position: int,
    intervals: list[GeneInterval],
    build: str,
    proximity_window: int,
) -> list[GeneEvidence]:
    """Nearest, proximity and overlap evidence for one variant position against gene intervals."""
    records: list[GeneEvidence] = []
    chromosome_intervals = [
        gene for gene in intervals if gene.chromosome == chromosome
    ]
    distances = [
        (gene, interval_distance(position, gene.start, gene.end))
        for gene in chromosome_intervals
    ]
    if distances:
        minimum = min(distance for _, distance in distances)
        for gene, distance in distances:
            if distance == minimum:
                records.append(
                    GeneEvidence(
                        locus_id=locus.locus_id,
                        lead_variant=locus.lead_variant,
                        lead_p=locus.lead_p,
                        variant_id=variant_id,
                        gene_id=gene.gene_id,
                        gene_symbol=gene.gene_symbol,
                        mapping_method="nearest",
                        distance_bp=distance,
                        consequence="",
                        genome_build=build,
                        source="gene_reference",
                        evidence_strength="nearest_positional",
                    )
                )
            if 0 < distance <= proximity_window:
                records.append(
                    GeneEvidence(
                        locus_id=locus.locus_id,
                        lead_variant=locus.lead_variant,
                        lead_p=locus.lead_p,
                        variant_id=variant_id,
                        gene_id=gene.gene_id,
                        gene_symbol=gene.gene_symbol,
                        mapping_method="proximity",
                        distance_bp=distance,
                        consequence="",
                        genome_build=build,
                        source="gene_reference",
                        evidence_strength="proximity_only",
                    )
                )
            if distance == 0:
                records.append(
                    GeneEvidence(
                        locus_id=locus.locus_id,
                        lead_variant=locus.lead_variant,
                        lead_p=locus.lead_p,
                        variant_id=variant_id,
                        gene_id=gene.gene_id,
                        gene_symbol=gene.gene_symbol,
                        mapping_method="overlap",
                        distance_bp=0,
                        consequence="",
                        genome_build=build,
                        source="gene_reference",
                        evidence_strength="direct_overlap",
                    )
                )
    return records


def map_variants_to_genes(
    loci: Iterable[LocusRecord],
    annotations: Iterable[VEPAnnotation],
    *,
    gwas_build: str,
    annotation_build: str,
    gene_intervals: Iterable[GeneInterval] = (),
    gene_reference_build: str | None = None,
    proximity_window: int = 250_000,
) -> list[GeneEvidence]:
    build = require_matching_builds(gwas_build, annotation_build, "VEP annotation")
    intervals = list(gene_intervals)
    if intervals:
        if not gene_reference_build:
            raise AnnotationError("Gene-reference build must be explicitly declared")
        require_matching_builds(gwas_build, gene_reference_build, "gene reference")
    if proximity_window < 0:
        raise ValueError("proximity window cannot be negative")

    locus_by_variant: dict[str, list[LocusRecord]] = {}
    for locus in loci:
        require_matching_builds(gwas_build, locus.genome_build, "locus")
        for variant_id in locus.clump_members:
            locus_by_variant.setdefault(variant_id, []).append(locus)

    evidence: list[GeneEvidence] = []
    seen: set[tuple] = set()

    def add(record: GeneEvidence) -> None:
        key = (
            record.locus_id,
            record.variant_id,
            record.gene_id,
            record.mapping_method,
            record.consequence,
        )
        if key not in seen:
            seen.add(key)
            evidence.append(record)

    for annotation in annotations:
        require_matching_builds(gwas_build, annotation.genome_build, "VEP record")
        linked_loci = locus_by_variant.get(annotation.variant_id, [])
        for locus in linked_loci:
            for consequence in annotation.gene_consequences:
                joined = ";".join(consequence.consequences)
                if consequence.overlaps_gene:
                    add(
                        GeneEvidence(
                            locus_id=locus.locus_id,
                            lead_variant=locus.lead_variant,
                            lead_p=locus.lead_p,
                            variant_id=annotation.variant_id,
                            gene_id=consequence.gene_id,
                            gene_symbol=consequence.gene_symbol,
                            mapping_method="overlap",
                            distance_bp=0,
                            consequence=joined,
                            genome_build=build,
                            source="Ensembl VEP",
                            evidence_strength="direct_overlap",
                        )
                    )
                if consequence.protein_altering:
                    add(
                        GeneEvidence(
                            locus_id=locus.locus_id,
                            lead_variant=locus.lead_variant,
                            lead_p=locus.lead_p,
                            variant_id=annotation.variant_id,
                            gene_id=consequence.gene_id,
                            gene_symbol=consequence.gene_symbol,
                            mapping_method="coding_consequence",
                            distance_bp=0,
                            consequence=joined,
                            genome_build=build,
                            source="Ensembl VEP",
                            evidence_strength="protein_altering",
                        )
                    )

            for record in _positional_evidence(
                locus, annotation.variant_id, annotation.chromosome, annotation.position,
                intervals, build, proximity_window,
            ):
                add(record)
    return sorted(
        evidence,
        key=lambda item: (
            item.locus_id,
            item.variant_id,
            item.gene_id,
            item.mapping_method,
            item.consequence,
        ),
    )


def map_leads_to_genes_positional(
    loci: Iterable[LocusRecord],
    *,
    gwas_build: str,
    gene_intervals: Iterable[GeneInterval],
    gene_reference_build: str,
    proximity_window: int = 250_000,
) -> list[GeneEvidence]:
    """Positional-only mapping (no VEP): nearest/proximity/overlap evidence from each locus lead position."""
    build = require_matching_builds(gwas_build, gene_reference_build, "gene reference")
    intervals = list(gene_intervals)
    if not intervals:
        raise AnnotationError("Positional-only mapping requires a non-empty gene reference")
    if proximity_window < 0:
        raise ValueError("proximity window cannot be negative")
    evidence: list[GeneEvidence] = []
    seen: set[tuple] = set()
    for locus in loci:
        require_matching_builds(gwas_build, locus.genome_build, "locus")
        for record in _positional_evidence(
            locus, locus.lead_variant, locus.chromosome, locus.position, intervals, build, proximity_window
        ):
            key = (record.locus_id, record.variant_id, record.gene_id, record.mapping_method, record.consequence)
            if key not in seen:
                seen.add(key)
                evidence.append(record)
    return sorted(
        evidence,
        key=lambda item: (item.locus_id, item.variant_id, item.gene_id, item.mapping_method, item.consequence),
    )


def write_gene_evidence(records: Iterable[GeneEvidence], path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fields = [field.name for field in GeneEvidence.__dataclass_fields__.values()]
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for record in records:
            writer.writerow(asdict(record))
    return output


def read_gene_evidence(path: str | Path) -> list[GeneEvidence]:
    records: list[GeneEvidence] = []
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            records.append(
                GeneEvidence(
                    locus_id=row["locus_id"],
                    lead_variant=row["lead_variant"],
                    lead_p=float(row["lead_p"]),
                    variant_id=row["variant_id"],
                    gene_id=row["gene_id"],
                    gene_symbol=row["gene_symbol"],
                    mapping_method=row["mapping_method"],
                    distance_bp=int(row["distance_bp"]),
                    consequence=row["consequence"],
                    genome_build=row["genome_build"],
                    source=row["source"],
                    evidence_strength=row["evidence_strength"],
                )
            )
    return records
