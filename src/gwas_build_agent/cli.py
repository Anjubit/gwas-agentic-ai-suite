from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from gwas_build_agent import __version__
from gwas_build_agent.agent import GenomeBuildAgent
from gwas_build_agent.tools.coordinate_inference import DEFAULT_SAMPLE_SEED
from gwas_build_agent.batch import scan_folder
from gwas_build_agent.benchmark import benchmark_catalog_folder
from gwas_build_agent.reference import build_position_index, build_sqlite_reference
from gwas_build_agent.report import (
    write_html,
    write_json,
    write_run_bundle,
    write_tsv,
)


def _add_reference_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--infer-coordinates", action="store_true", help="Use reference-backed inference when explicit evidence is absent/weak.")
    parser.add_argument("--validate-coordinates", action="store_true", help="Cross-check an explicit build call against reference coordinates.")
    parser.add_argument(
        "--grch37-reference",
        type=Path,
        help=(
            "GRCh37 mapping (.tsv, .txt, .tsv.gz, .txt.gz, .bgz, "
            "or supported SQLite index)."
        ),
    )
    parser.add_argument(
        "--grch38-reference",
        type=Path,
        help=(
            "GRCh38 mapping (.tsv, .txt, .tsv.gz, .txt.gz, .bgz, "
            "or supported SQLite index)."
        ),
    )
    parser.add_argument("--sample-size", type=int, default=10000, help="Size of the seeded random variant sample for inference (default: 10000).")
    parser.add_argument("--seed", type=int, default=DEFAULT_SAMPLE_SEED, dest="sample_seed", help=f"Seed of the reproducible variant sample (default: {DEFAULT_SAMPLE_SEED}).")
    parser.add_argument("--cache-dir", type=Path, default=None, help="Cache inference results keyed by input/reference checksums (default: $GWAS_BUILD_AGENT_CACHE_DIR, else disabled).")
    parser.add_argument(
        "--min-evaluable",
        "--min-evaluable-variants",
        dest="min_evaluable",
        type=int,
        default=1000,
        help="Minimum reference-evaluable variants required (default: 1000).",
    )
    parser.add_argument(
        "--min-match-rate",
        type=float,
        default=0.70,
        help="Minimum winning exact-coordinate match rate (default: 0.70).",
    )
    parser.add_argument(
        "--min-match-rate-difference",
        type=float,
        default=0.10,
        help="Minimum match-rate separation between builds (default: 0.10).",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gwas-build-agent", description="Deterministic GWAS genome-build detection and validation")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    detect = sub.add_parser("detect", help="Detect the genome build of one summary-statistics file")
    detect.add_argument("file", type=Path)
    detect.add_argument("--metadata", type=Path)
    detect.add_argument("--json", action="store_true", dest="as_json")
    detect.add_argument(
        "--output",
        type=Path,
        help=(
            "Write result.json, run_manifest.json, and an offline HTML report "
            "to this run directory."
        ),
    )
    _add_reference_args(detect)

    scan = sub.add_parser("scan", help="Recursively scan a folder of summary-statistics files")
    scan.add_argument("folder", type=Path)
    scan.add_argument("--output", type=Path, default=Path("gwas-build-agent-results"))
    _add_reference_args(scan)

    ref = sub.add_parser("build-reference", help="Create an indexed SQLite reference from a variant-coordinate table")
    ref.add_argument("input", type=Path)
    ref.add_argument("output", type=Path)
    ref.add_argument("--variant-col")
    ref.add_argument("--chromosome-col")
    ref.add_argument("--position-col")
    ref.add_argument("--overwrite", action="store_true")

    pidx = sub.add_parser("build-position-index", help="Build a compact memory-mapped position index from a reference table (one-off)")
    pidx.add_argument("input", type=Path)
    pidx.add_argument("output", type=Path)
    pidx.add_argument("--overwrite", action="store_true")

    bench = sub.add_parser("benchmark-catalog", help="Benchmark against declared genome_assembly in a local GWAS Catalog-style folder")
    bench.add_argument("folder", type=Path)
    bench.add_argument("--output", type=Path, default=Path("gwas-build-agent-benchmark"))
    bench.add_argument("--force-inference", action="store_true", help="Hide metadata from the detector and evaluate coordinate inference against it.")
    _add_reference_args(bench)

    doctor = sub.add_parser("doctor", help="Check installation and optional reference resources")
    doctor.add_argument("--grch37-reference", type=Path)
    doctor.add_argument("--grch38-reference", type=Path)

    return parser


def cmd_detect(args: argparse.Namespace) -> int:
    agent = GenomeBuildAgent()
    result = agent.detect(
        args.file,
        metadata_path=args.metadata,
        infer_coordinates=args.infer_coordinates,
        validate_coordinates=args.validate_coordinates,
        grch37_reference=args.grch37_reference,
        grch38_reference=args.grch38_reference,
        sample_size=args.sample_size,
        min_evaluable=args.min_evaluable,
        min_match_rate=args.min_match_rate,
        min_match_rate_difference=args.min_match_rate_difference,
        sample_seed=args.sample_seed,
        cache_dir=args.cache_dir,
    )
    report_paths = None
    if args.output is not None:
        resolved_metadata = result.diagnostics.get("metadata_path")
        manifest = {
            "input_filename": args.file.name,
            "input_path": str(args.file.resolve()),
            "metadata_path": resolved_metadata,
            "grch37_reference": (
                str(args.grch37_reference.resolve())
                if args.grch37_reference is not None
                else None
            ),
            "grch38_reference": (
                str(args.grch38_reference.resolve())
                if args.grch38_reference is not None
                else None
            ),
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "software_version": __version__,
            "parameters": {
                "infer_coordinates": args.infer_coordinates,
                "validate_coordinates": args.validate_coordinates,
                "sample_size": args.sample_size,
                "min_evaluable_variants": args.min_evaluable,
                "min_match_rate": args.min_match_rate,
                "min_match_rate_difference": args.min_match_rate_difference,
            },
        }
        report_paths = write_run_bundle(result, args.output, manifest=manifest)
    if args.as_json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(f"Build:      {result.genome_build}")
        print(f"Status:     {result.status}")
        print(f"Confidence: {result.confidence}")
        print(f"Method:     {result.method}")
        for warning in result.warnings:
            print(f"Warning:    {warning}")
        if report_paths is not None:
            print(f"HTML report: {report_paths['html_report']}")
    return 0 if result.status not in {"ERROR"} else 2


def cmd_scan(args: argparse.Namespace) -> int:
    args.output.mkdir(parents=True, exist_ok=True)
    rows = scan_folder(
        args.folder,
        infer_coordinates=args.infer_coordinates,
        grch37_reference=args.grch37_reference,
        grch38_reference=args.grch38_reference,
        sample_size=args.sample_size,
        min_evaluable=args.min_evaluable,
        min_match_rate=args.min_match_rate,
        min_match_rate_difference=args.min_match_rate_difference,
    )
    write_json(rows, args.output / "build_detection_results.json")
    write_tsv(rows, args.output / "build_detection_results.tsv")
    write_html(rows, args.output / "build_detection_report.html")
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["genome_build"]] = counts.get(row["genome_build"], 0) + 1
    print(json.dumps({"files_scanned": len(rows), "build_counts": counts, "output": str(args.output)}, indent=2))
    return 0


def cmd_benchmark(args: argparse.Namespace) -> int:
    args.output.mkdir(parents=True, exist_ok=True)
    rows, summary = benchmark_catalog_folder(
        args.folder, force_inference=args.force_inference,
        grch37_reference=args.grch37_reference, grch38_reference=args.grch38_reference,
        sample_size=args.sample_size, min_evaluable=args.min_evaluable,
        min_match_rate=args.min_match_rate,
        min_match_rate_difference=args.min_match_rate_difference,
    )
    write_json(rows, args.output / "catalog_benchmark_results.json")
    write_tsv([
        {
            "file": r["file"], "status": r["result"], "genome_build": r["detected_build"],
            "confidence": r["confidence"], "method": r["method"], "metadata": r["metadata"],
            "warnings": [f"expected={r.get('expected_build')}"] + r.get("warnings", []),
        } for r in rows
    ], args.output / "catalog_benchmark_results.tsv")
    write_html([
        {
            "file": r["file"], "status": r["result"], "genome_build": r["detected_build"],
            "confidence": r["confidence"], "method": r["method"],
            "warnings": [f"expected={r.get('expected_build')}"] + r.get("warnings", []),
        } for r in rows
    ], args.output / "catalog_benchmark_report.html", title="GWAS Build Agent Catalog Benchmark")
    (args.output / "catalog_benchmark_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


def cmd_build_reference(args: argparse.Namespace) -> int:
    stats = build_sqlite_reference(
        args.input, args.output,
        variant_col=args.variant_col,
        chromosome_col=args.chromosome_col,
        position_col=args.position_col,
        overwrite=args.overwrite,
    )
    print(json.dumps({"reference": str(args.output), **stats}, indent=2))
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    checks = {
        "python": sys.version.split()[0],
        "package_version": __version__,
        "grch37_reference": str(args.grch37_reference) if args.grch37_reference else None,
        "grch37_exists": bool(args.grch37_reference and args.grch37_reference.exists()),
        "grch38_reference": str(args.grch38_reference) if args.grch38_reference else None,
        "grch38_exists": bool(args.grch38_reference and args.grch38_reference.exists()),
    }
    print(json.dumps(checks, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "detect":
        return cmd_detect(args)
    if args.command == "scan":
        return cmd_scan(args)
    if args.command == "build-reference":
        return cmd_build_reference(args)
    if args.command == "build-position-index":
        print(json.dumps(build_position_index(args.input, args.output, overwrite=args.overwrite), indent=2))
        return 0
    if args.command == "benchmark-catalog":
        return cmd_benchmark(args)
    if args.command == "doctor":
        return cmd_doctor(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
