from __future__ import annotations

import argparse
import json
from pathlib import Path

from gwas_pipeline import __version__
from gwas_pipeline.config import load_config, require_keys
from gwas_pipeline.harmonize import HARMONIZED_FIELDS, harmonize_rows
from gwas_pipeline.io import describe_input, read_table, write_table
from gwas_pipeline.logging_utils import setup_logger
from gwas_pipeline.mapping import resolve_mapping
from gwas_pipeline.metrics import MetricsBundle
from gwas_pipeline.qc import QC_STEPS_FIELDS, apply_qc
from gwas_pipeline.reporting import build_report
from gwas_pipeline.schema import RunConfigPaths, RunContext, build_artifact_paths
from gwas_pipeline.utils import ensure_parent, slugify, utc_timestamp


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="GWAS pipeline Phase 5 reporting CLI.")
    parser.add_argument("--input", required=True, help="Path to the input summary statistics file.")
    parser.add_argument("--output-prefix", required=True, help="Prefix for output artifacts.")
    parser.add_argument("--mapping", required=True, help="Mapping config in JSON or YAML.")
    parser.add_argument("--study-config", required=True, help="Study metadata config in JSON or YAML.")
    parser.add_argument("--qc-profile", required=True, help="QC profile config in JSON or YAML.")
    parser.add_argument("--outdir", default=".", help="Output directory for run artifacts.")
    parser.add_argument("--verbose", action="store_true", help="Increase console log verbosity.")
    return parser


def _validate_configs(mapping_cfg: dict, study_cfg: dict, qc_cfg: dict) -> None:
    require_keys(
        mapping_cfg,
        ["snp_id", "chr", "pos", "effect_allele", "other_allele", "pvalue"],
        "mapping config",
    )
    require_keys(study_cfg, ["phenotype_name", "study_type", "genome_build"], "study config")
    require_keys(qc_cfg, ["profile_name"], "QC profile config")
    study_type = study_cfg["study_type"]
    if study_type not in {"continuous", "case_control"}:
        raise ValueError("study config 'study_type' must be 'continuous' or 'case_control'.")
    if study_type == "continuous" and study_cfg.get("n_study") in (None, ""):
        raise ValueError("continuous study config requires 'n_study'.")
    if study_type == "case_control":
        require_keys(study_cfg, ["n_cases", "n_controls"], "case-control study config")


def _write_run_context(context: RunContext, outdir: Path) -> Path:
    path = outdir / f"{context.output_prefix}.run_context.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(context.to_dict(), handle, indent=2, sort_keys=True)
    return path


def main() -> int:
    args = build_parser().parse_args()

    output_prefix = slugify(args.output_prefix)
    output_dir = Path(args.outdir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    artifacts = build_artifact_paths(output_dir, output_prefix)
    ensure_parent(Path(artifacts.run_log))
    logger = setup_logger(artifacts.run_log, verbose=args.verbose)

    started_at = utc_timestamp()
    input_exists, input_size_bytes = describe_input(args.input)

    context = RunContext(
        run_id=f"{output_prefix}_{started_at.replace(':', '').replace('-', '')}",
        started_at_utc=started_at,
        package_version=__version__,
        input_path=str(Path(args.input).resolve()),
        output_prefix=output_prefix,
        output_dir=str(output_dir),
        artifacts=artifacts,
        configs=RunConfigPaths(
            mapping=str(Path(args.mapping).resolve()),
            study_config=str(Path(args.study_config).resolve()),
            qc_profile=str(Path(args.qc_profile).resolve()),
        ),
        input_exists=input_exists,
        input_size_bytes=input_size_bytes,
    )

    metrics = MetricsBundle(run_id=context.run_id, started_at_utc=context.started_at_utc)
    metrics.add_stage(
        "phase_5_bootstrap",
        "started",
        {
            "input_path": context.input_path,
            "output_dir": context.output_dir,
            "output_prefix": context.output_prefix,
        },
    )

    logger.info("Starting GWAS pipeline Phase 5 run")
    logger.info("Run ID: %s", context.run_id)
    logger.info("Input path: %s", context.input_path)
    logger.info("Output directory: %s", context.output_dir)
    logger.info("Output prefix: %s", context.output_prefix)

    if not context.input_exists:
        logger.warning("Input file does not exist yet: %s", context.input_path)
    else:
        logger.info("Input file size (bytes): %s", context.input_size_bytes)

    mapping_cfg = load_config(args.mapping)
    study_cfg = load_config(args.study_config)
    qc_cfg = load_config(args.qc_profile)
    _validate_configs(mapping_cfg, study_cfg, qc_cfg)

    metrics.add_stage(
        "config_loading",
        "completed",
        {
            "mapping_keys": sorted(mapping_cfg.keys()),
            "study_keys": sorted(study_cfg.keys()),
            "qc_profile_keys": sorted(qc_cfg.keys()),
        },
    )

    delimiter = mapping_cfg.get("delimiter")
    input_columns, input_frame = read_table(args.input, delimiter=delimiter if isinstance(delimiter, str) else None)
    resolved_mapping = resolve_mapping(mapping_cfg, input_columns)
    metrics.add_stage(
        "input_ingestion",
        "completed",
        {
            "input_columns": input_columns,
            "input_row_count": int(len(input_frame)),
            "delimiter": delimiter if isinstance(delimiter, str) else "auto",
        },
    )

    harmonized = harmonize_rows(
        input_frame,
        resolved_mapping.columns,
        study_cfg,
        source_file=Path(args.input).name,
        pvalue_scale=resolved_mapping.pvalue_scale,
    )
    qc_result = apply_qc(harmonized.frame, qc_cfg)
    write_table(context.artifacts.harmonized_tsv_gz, qc_result.harmonized_frame, HARMONIZED_FIELDS)
    write_table(context.artifacts.filtered_tsv_gz, qc_result.filtered_frame, HARMONIZED_FIELDS)
    write_table(context.artifacts.qc_steps_tsv, qc_result.qc_steps, QC_STEPS_FIELDS)
    metrics.add_stage("mapping_resolution", "completed", {"resolved_mapping": resolved_mapping.columns})
    metrics.add_stage("harmonization", "completed", harmonized.summary)
    metrics.add_stage("qc_filtering", "completed", qc_result.summary)

    run_context_path = _write_run_context(context, output_dir)
    metrics.write_json(context.artifacts.qc_metrics_json)
    report = build_report(run_context_path, context.artifacts.qc_metrics_json)
    metrics.add_stage(
        "reporting",
        report.status,
        {"status": report.status, "message": report.message, "path": report.path},
    )
    metrics.write_json(context.artifacts.qc_metrics_json)

    logger.info("Config loading complete")
    logger.info("Input columns: %s", ", ".join(input_columns))
    logger.info("Read input rows: %s", len(input_frame))
    logger.info("Resolved mapping: %s", resolved_mapping.columns)
    logger.info("Harmonized rows written: %s", harmonized.summary["harmonized_row_count"])
    logger.info("Missing beta count after harmonization: %s", harmonized.summary["missing_beta_count"])
    logger.info("Missing se count after harmonization: %s", harmonized.summary["missing_se_count"])
    logger.info("QC passed rows: %s", qc_result.summary["qc_passed_rows"])
    logger.info("QC excluded rows: %s", qc_result.summary["qc_excluded_rows"])
    logger.info("QC flagged retained rows: %s", qc_result.summary["qc_flagged_rows"])
    logger.info("Run context written to: %s", run_context_path)
    logger.info("Metrics scaffold written to: %s", context.artifacts.qc_metrics_json)
    logger.info("Harmonized output written to: %s", context.artifacts.harmonized_tsv_gz)
    logger.info("Filtered output written to: %s", context.artifacts.filtered_tsv_gz)
    logger.info("QC steps written to: %s", context.artifacts.qc_steps_tsv)
    logger.info("HTML report written to: %s", context.artifacts.qc_report_html)
    logger.info("Phase 5 completed successfully")

    print(f"Run context: {run_context_path}")
    print(f"Log file: {context.artifacts.run_log}")
    print(f"Harmonized output: {context.artifacts.harmonized_tsv_gz}")
    print(f"Filtered output: {context.artifacts.filtered_tsv_gz}")
    print(f"QC steps: {context.artifacts.qc_steps_tsv}")
    print(f"HTML report: {context.artifacts.qc_report_html}")
    print(f"Metrics: {context.artifacts.qc_metrics_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
