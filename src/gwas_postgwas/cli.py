"""Command-line interface for deterministic post-GWAS analysis."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml

from gwas_postgwas import __version__
from gwas_postgwas.annotation.gene_mapping import read_gene_evidence
from gwas_postgwas.exceptions import PostGWASError
from gwas_postgwas.io.sumstats import inspect_summary_statistics
from gwas_postgwas.loci.clumping import ClumpConfig, LDReferencePanel
from gwas_postgwas.loci.locus_definition import read_loci
from gwas_postgwas.workflow import (
    clump_summary_statistics,
    map_loci_to_genes,
    prioritise_gene_evidence,
    run_pipeline,
)


def _load_yaml(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        payload = yaml.safe_load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"Expected a YAML object in {path}")
    return payload


def _print(payload: Any) -> None:
    print(json.dumps(payload, indent=2))


def _add_build(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--genome-build",
        required=True,
        help="Explicit GWAS genome build (GRCh36, GRCh37, or GRCh38)",
    )


def _add_reference(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--reference", required=True, help="PLINK BED/BIM/FAM prefix")
    parser.add_argument("--reference-genome-build", required=True)
    parser.add_argument("--reference-ancestry", required=True)
    parser.add_argument("--reference-source", required=True)
    parser.add_argument("--reference-id", required=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gwas-postgwas")
    parser.add_argument("--version", action="version", version=__version__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect_parser = subparsers.add_parser("inspect", help="Validate summary-statistics schema")
    inspect_parser.add_argument("input")
    _add_build(inspect_parser)
    inspect_parser.add_argument("--column-map", help="Optional canonical-to-source YAML mapping")

    clump_parser = subparsers.add_parser("clump", help="Run PLINK 1.9 LD clumping")
    clump_parser.add_argument("input")
    _add_build(clump_parser)
    _add_reference(clump_parser)
    clump_parser.add_argument("--plink", default="plink")
    clump_parser.add_argument("--p1", type=float, default=5e-8)
    clump_parser.add_argument("--p2", type=float, default=1e-5)
    clump_parser.add_argument("--r2", type=float, default=0.1)
    clump_parser.add_argument("--kb", type=int, default=250)
    clump_parser.add_argument("--genome-wide-threshold", type=float, default=5e-8)
    clump_parser.add_argument("--suggestive-threshold", type=float, default=1e-5)
    clump_parser.add_argument("--column-map")
    clump_parser.add_argument("--output", required=True)

    map_parser = subparsers.add_parser("map-genes", help="Map build-matched VEP variants to genes")
    map_parser.add_argument("loci")
    map_parser.add_argument("--annotations", required=True, help="Saved local VEP JSON/JSONL")
    _add_build(map_parser)
    map_parser.add_argument("--annotation-build", required=True)
    map_parser.add_argument("--gene-reference")
    map_parser.add_argument("--gene-reference-build")
    map_parser.add_argument("--proximity-window", type=int, default=250000)
    map_parser.add_argument("--output", required=True)

    prioritise_parser = subparsers.add_parser(
        "prioritise", help="Rank genes by deterministic evidence tiers"
    )
    prioritise_parser.add_argument("evidence")
    prioritise_parser.add_argument("--output", required=True)

    run_parser = subparsers.add_parser("run", help="Run the configured v0.1 workflow")
    run_parser.add_argument("input")
    run_parser.add_argument("--config", required=True)
    run_parser.add_argument("--output", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(arguments)
    command = ["gwas-postgwas", *arguments]
    try:
        if args.command == "inspect":
            overrides = _load_yaml(args.column_map) if args.column_map else None
            result = inspect_summary_statistics(args.input, args.genome_build, overrides)
            _print(result.to_dict())
            return 0 if result.valid else 2

        if args.command == "clump":
            reference = LDReferencePanel(
                path=args.reference,
                genome_build=args.reference_genome_build,
                ancestry=args.reference_ancestry,
                source=args.reference_source,
                reference_identifier=args.reference_id,
            )
            config = ClumpConfig(
                p1=args.p1,
                p2=args.p2,
                r2=args.r2,
                kb=args.kb,
                genome_wide_threshold=args.genome_wide_threshold,
                suggestive_threshold=args.suggestive_threshold,
            )
            overrides = _load_yaml(args.column_map) if args.column_map else None
            artifacts = clump_summary_statistics(
                args.input,
                genome_build=args.genome_build,
                reference=reference,
                config=config,
                output_dir=args.output,
                column_overrides=overrides,
                plink_executable=args.plink,
                command=command,
            )
            _print(
                {
                    "status": "COMPLETED",
                    "loci": len(artifacts.loci),
                    "loci_path": str(artifacts.loci_path),
                    "manifest": str(artifacts.manifest_path),
                }
            )
            return 0

        if args.command == "map-genes":
            loci = read_loci(args.loci)
            artifacts = map_loci_to_genes(
                loci,
                args.annotations,
                genome_build=args.genome_build,
                annotation_build=args.annotation_build,
                output_dir=args.output,
                gene_reference_path=args.gene_reference,
                gene_reference_build=args.gene_reference_build,
                proximity_window=args.proximity_window,
                command=command,
            )
            _print(
                {
                    "status": "COMPLETED",
                    "evidence_rows": len(artifacts.evidence),
                    "evidence_path": str(artifacts.evidence_path),
                    "manifest": str(artifacts.manifest_path),
                }
            )
            return 0

        if args.command == "prioritise":
            evidence = read_gene_evidence(args.evidence)
            artifacts = prioritise_gene_evidence(evidence, args.output)
            _print(
                {
                    "status": "COMPLETED",
                    "genes": len(artifacts.priorities),
                    "prioritisation": str(artifacts.priorities_path),
                }
            )
            return 0

        if args.command == "run":
            config = _load_yaml(args.config)
            result = run_pipeline(args.input, config, args.output, command=command)
            _print(result)
            return 0
    except (PostGWASError, OSError, ValueError, KeyError) as exc:
        code = getattr(exc, "code", "configuration_error")
        print(json.dumps({"status": "ERROR", "error_code": code, "message": str(exc)}, indent=2), file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
