"""Deterministic orchestration shared by the CLI and Snakemake wrapper."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gwas_postgwas.annotation.gene_mapping import (
    GeneEvidence,
    map_leads_to_genes_positional,
    map_variants_to_genes,
    read_gene_intervals,
    write_gene_evidence,
)
from gwas_postgwas.annotation.vep import (
    LocalVEPBackend,
    VEPConfig,
    parse_vep_json,
    write_vep_vcf,
)
from gwas_postgwas.exceptions import AnnotationError, InputValidationError
from gwas_postgwas.io.sumstats import (
    inspect_summary_statistics,
    require_valid_variants,
    write_plink_clump_input,
)
from gwas_postgwas.loci.clumping import (
    ClumpConfig,
    LDReferencePanel,
    Plink19Backend,
    parse_plink_clumped,
    require_matching_builds,
)
from gwas_postgwas.loci.locus_definition import LocusRecord, construct_loci, write_loci
from gwas_postgwas.prioritisation.gene_scoring import (
    GenePriority,
    prioritise_genes,
    write_priorities,
)
from gwas_postgwas.provenance.manifest import RunManifest
from gwas_postgwas.reporting.report import write_report


@dataclass(frozen=True)
class ClumpingArtifacts:
    loci: tuple[LocusRecord, ...]
    loci_path: Path
    clump_input_path: Path
    plink_output_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class MappingArtifacts:
    evidence: tuple[GeneEvidence, ...]
    evidence_path: Path
    manifest_path: Path


@dataclass(frozen=True)
class PrioritisationArtifacts:
    priorities: tuple[GenePriority, ...]
    priorities_path: Path


def _prepare_output_directory(path: str | Path) -> Path:
    output = Path(path)
    if output.exists() and any(output.iterdir()):
        raise InputValidationError(f"Output directory is not empty; refusing to overwrite: {output}")
    output.mkdir(parents=True, exist_ok=True)
    return output


def clump_summary_statistics(
    input_path: str | Path,
    *,
    genome_build: str,
    reference: LDReferencePanel,
    config: ClumpConfig,
    output_dir: str | Path,
    column_overrides: dict[str, str] | None = None,
    plink_executable: str = "plink",
    command: list[str] | None = None,
) -> ClumpingArtifacts:
    output = _prepare_output_directory(output_dir)
    inspection = inspect_summary_statistics(input_path, genome_build, column_overrides)
    if not inspection.valid:
        raise InputValidationError(
            "; ".join(issue.message for issue in inspection.issues)
        )
    build = require_matching_builds(genome_build, reference.genome_build, "LD reference")
    variants = require_valid_variants(input_path, genome_build, column_overrides)
    clump_input = write_plink_clump_input(variants, output / "plink_clump_input.tsv")
    backend = Plink19Backend(plink_executable)
    execution = backend.execute(clump_input, reference, output / "plink_clump", config)
    plink_output = output / "plink_clump.clumped"
    parsed = parse_plink_clumped(plink_output)
    loci = construct_loci(
        parsed,
        p1=config.p1,
        p2=config.p2,
        r2=config.r2,
        kb=config.kb,
        reference_panel=reference.reference_identifier,
        ancestry=reference.ancestry,
        genome_build=build,
        method=backend.name,
        command_used=execution.command,
        genome_wide_threshold=config.genome_wide_threshold,
        suggestive_threshold=config.suggestive_threshold,
    )
    loci_path = write_loci(loci, output / "loci.tsv")
    manifest = RunManifest(
        run_id=output.name,
        command=command or list(execution.command),
        configuration={"operation": "clump"},
        tool_versions={"plink": execution.executable_version},
        genome_builds={"gwas": build, "ld_reference": build},
        reference_panel=reference.to_dict(),
        thresholds={
            "p1": config.p1,
            "p2": config.p2,
            "r2": config.r2,
            "kb": config.kb,
            "genome_wide": config.genome_wide_threshold,
            "suggestive": config.suggestive_threshold,
        },
    )
    manifest.add_input(input_path, "summary_statistics")
    for suffix in (".bed", ".bim", ".fam"):
        manifest.add_input(f"{reference.path}{suffix}", f"ld_reference{suffix}")
    manifest.add_outputs([clump_input, plink_output, loci_path])
    manifest_path = manifest.write(output / "clump_manifest.json")
    return ClumpingArtifacts(tuple(loci), loci_path, clump_input, plink_output, manifest_path)


def map_loci_to_genes(
    loci: list[LocusRecord],
    annotations_path: str | Path,
    *,
    genome_build: str,
    annotation_build: str,
    output_dir: str | Path,
    gene_reference_path: str | Path | None = None,
    gene_reference_build: str | None = None,
    proximity_window: int = 250_000,
    command: list[str] | None = None,
    vep_metadata: dict[str, Any] | None = None,
) -> MappingArtifacts:
    output = _prepare_output_directory(output_dir)
    require_matching_builds(genome_build, annotation_build, "VEP annotation")
    annotations = parse_vep_json(annotations_path)
    for annotation in annotations:
        require_matching_builds(genome_build, annotation.genome_build, "VEP record")
    intervals = []
    if gene_reference_path:
        if not gene_reference_build:
            raise AnnotationError("Gene-reference build must be supplied with a gene reference")
        intervals = read_gene_intervals(gene_reference_path, gene_reference_build)
    evidence = map_variants_to_genes(
        loci,
        annotations,
        gwas_build=genome_build,
        annotation_build=annotation_build,
        gene_intervals=intervals,
        gene_reference_build=gene_reference_build,
        proximity_window=proximity_window,
    )
    evidence_path = write_gene_evidence(evidence, output / "gene_evidence.tsv")
    manifest = RunManifest(
        run_id=output.name,
        command=command or [],
        configuration={"operation": "map-genes", "proximity_window": proximity_window},
        genome_builds={
            "gwas": genome_build,
            "annotation": annotation_build,
            **({"gene_reference": gene_reference_build} if gene_reference_build else {}),
        },
        vep=vep_metadata or {
            "backend": "precomputed",
            "path": str(annotations_path),
            "version": "not_reported",
        },
    )
    manifest.add_input(annotations_path, "vep_annotations")
    if gene_reference_path:
        manifest.add_input(gene_reference_path, "gene_reference")
    manifest.add_outputs([evidence_path])
    manifest_path = manifest.write(output / "mapping_manifest.json")
    return MappingArtifacts(tuple(evidence), evidence_path, manifest_path)


ANNOTATION_MODES = ("vep", "positional_only")
# Keys that configure VEP; they conflict with an explicit positional-only (VEP NOT_RUN) declaration.
VEP_ONLY_KEYS = ("precomputed_json", "executable", "cache_dir", "cache_version", "fasta")


def annotation_mode(annotation_config: dict[str, Any]) -> str:
    """Return the declared annotation mode; positional_only is never implied."""
    mode = annotation_config.get("mode", "vep")
    if mode not in ANNOTATION_MODES:
        raise AnnotationError(f"Unsupported annotation mode: {mode!r}")
    if mode == "positional_only":
        conflicting = [key for key in VEP_ONLY_KEYS if annotation_config.get(key)]
        if conflicting:
            raise AnnotationError(
                "positional_only annotation must not configure VEP: " + ", ".join(conflicting)
            )
        for key in ("gene_reference", "gene_reference_build", "vep_not_run_reason"):
            if not str(annotation_config.get(key) or "").strip():
                raise AnnotationError(f"positional_only annotation requires {key}")
    return mode


def map_loci_to_genes_positional(
    loci: list[LocusRecord],
    *,
    genome_build: str,
    gene_reference_path: str | Path,
    gene_reference_build: str,
    output_dir: str | Path,
    vep_metadata: dict[str, Any],
    proximity_window: int = 250_000,
    command: list[str] | None = None,
) -> MappingArtifacts:
    output = _prepare_output_directory(output_dir)
    intervals = read_gene_intervals(gene_reference_path, gene_reference_build)
    evidence = map_leads_to_genes_positional(
        loci,
        gwas_build=genome_build,
        gene_intervals=intervals,
        gene_reference_build=gene_reference_build,
        proximity_window=proximity_window,
    )
    evidence_path = write_gene_evidence(evidence, output / "gene_evidence.tsv")
    manifest = RunManifest(
        run_id=output.name,
        command=command or [],
        configuration={
            "operation": "map-genes",
            "mode": "positional_only",
            "mapped_variants": "lead",
            "proximity_window": proximity_window,
        },
        genome_builds={"gwas": genome_build, "gene_reference": gene_reference_build},
        vep=vep_metadata,
    )
    manifest.add_input(gene_reference_path, "gene_reference")
    manifest.add_outputs([evidence_path])
    manifest_path = manifest.write(output / "mapping_manifest.json")
    return MappingArtifacts(tuple(evidence), evidence_path, manifest_path)


def prioritise_gene_evidence(
    evidence: list[GeneEvidence], output_dir: str | Path
) -> PrioritisationArtifacts:
    output = _prepare_output_directory(output_dir)
    priorities = prioritise_genes(evidence)
    path = write_priorities(priorities, output / "gene_prioritisation.tsv")
    return PrioritisationArtifacts(tuple(priorities), path)


def run_pipeline(
    input_path: str | Path,
    config: dict[str, Any],
    output_dir: str | Path,
    *,
    command: list[str] | None = None,
) -> dict[str, Any]:
    output = _prepare_output_directory(output_dir)
    build = config["genome_build"]
    reference = LDReferencePanel(**config["reference_panel"])
    clump_config = ClumpConfig(**config.get("clumping", {}))
    annotation_config = config.get("annotation", {})
    mode = annotation_mode(annotation_config)
    clumping = clump_summary_statistics(
        input_path,
        genome_build=build,
        reference=reference,
        config=clump_config,
        output_dir=output / "clumping",
        column_overrides=config.get("columns"),
        plink_executable=config.get("plink_executable", "plink"),
        command=command,
    )

    evidence: list[GeneEvidence] = []
    priorities: list[GenePriority] = []
    annotations_path: Path | None = None
    vep_metadata: dict[str, Any] | None = None
    if mode == "positional_only":
        vep_metadata = {"status": "NOT_RUN", "reason": str(annotation_config["vep_not_run_reason"])}
    if clumping.loci and mode == "positional_only":
        mapping = map_loci_to_genes_positional(
            list(clumping.loci),
            genome_build=build,
            gene_reference_path=annotation_config["gene_reference"],
            gene_reference_build=annotation_config["gene_reference_build"],
            output_dir=output / "mapping",
            vep_metadata=vep_metadata,
            proximity_window=int(annotation_config.get("proximity_window", 250_000)),
            command=command,
        )
        evidence = list(mapping.evidence)
        prioritisation = prioritise_gene_evidence(evidence, output / "prioritisation")
        priorities = list(prioritisation.priorities)
    elif clumping.loci:
        if annotation_config.get("precomputed_json"):
            annotations_path = Path(annotation_config["precomputed_json"])
            vep_metadata = {
                "backend": "precomputed",
                "path": str(annotations_path),
                "version": annotation_config.get("version", "not_reported"),
                "cache_version": annotation_config.get("cache_version"),
                "genome_build": annotation_config["genome_build"],
            }
        else:
            variants = require_valid_variants(input_path, build, config.get("columns"))
            selected = {item for locus in clumping.loci for item in locus.clump_members}
            vcf = write_vep_vcf(
                [variant for variant in variants if variant.variant_id in selected],
                output / "annotation" / "vep_input.vcf",
            )
            vep_config = VEPConfig(
                genome_build=annotation_config["genome_build"],
                executable=annotation_config.get("executable", "vep"),
                cache_dir=annotation_config.get("cache_dir"),
                cache_version=annotation_config.get("cache_version"),
                fasta=annotation_config.get("fasta"),
            )
            annotations_path = output / "annotation" / "vep_output.json"
            execution = LocalVEPBackend(vep_config).execute(
                vcf, annotations_path, gwas_build=build
            )
            vep_metadata = execution.to_dict()

        mapping = map_loci_to_genes(
            list(clumping.loci),
            annotations_path,
            genome_build=build,
            annotation_build=annotation_config["genome_build"],
            output_dir=output / "mapping",
            gene_reference_path=annotation_config.get("gene_reference"),
            gene_reference_build=annotation_config.get("gene_reference_build"),
            proximity_window=int(annotation_config.get("proximity_window", 250_000)),
            command=command,
            vep_metadata=vep_metadata,
        )
        evidence = list(mapping.evidence)
        prioritisation = prioritise_gene_evidence(evidence, output / "prioritisation")
        priorities = list(prioritisation.priorities)

    report_path = write_report(output / "report.md", clumping.loci, priorities)
    manifest = RunManifest(
        run_id=output.name,
        command=command or list(sys.argv),
        configuration=config,
        genome_builds={"gwas": build, "ld_reference": reference.genome_build},
        reference_panel=reference.to_dict(),
        vep=vep_metadata,
        thresholds={
            "p1": clump_config.p1,
            "p2": clump_config.p2,
            "r2": clump_config.r2,
            "kb": clump_config.kb,
            "genome_wide": clump_config.genome_wide_threshold,
            "suggestive": clump_config.suggestive_threshold,
        },
    )
    manifest.add_input(input_path, "summary_statistics")
    for suffix in (".bed", ".bim", ".fam"):
        manifest.add_input(f"{reference.path}{suffix}", f"ld_reference{suffix}")
    if annotations_path and annotations_path.is_file():
        manifest.add_input(annotations_path, "vep_annotations")
    gene_reference = annotation_config.get("gene_reference")
    if gene_reference and Path(gene_reference).is_file():
        manifest.add_input(gene_reference, "gene_reference")
    output_paths = [clumping.loci_path, report_path]
    if evidence:
        output_paths.extend(
            [output / "mapping" / "gene_evidence.tsv", output / "prioritisation" / "gene_prioritisation.tsv"]
        )
    manifest.add_outputs(output_paths)
    manifest_path = manifest.write(output / "run_manifest.json")
    result = {
        "status": "COMPLETED",
        "genome_build": build,
        "loci": len(clumping.loci),
        "gene_evidence_rows": len(evidence),
        "prioritised_genes": len(priorities),
        "outputs": {
            "loci": str(clumping.loci_path),
            "gene_evidence": str(output / "mapping" / "gene_evidence.tsv") if evidence else None,
            "gene_prioritisation": str(output / "prioritisation" / "gene_prioritisation.tsv") if evidence else None,
            "report": str(report_path),
            "manifest": str(manifest_path),
        },
    }
    (output / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result
