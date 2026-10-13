# ----------------------------------------------------------------------------
# What:    The canonical GRCh37 harmoniser: map columns, check against GRCh37 with GWASLab, QC, derive GRCh38 positions.
# Inputs:  --input, --mapping, --study-config, --qc-profile, --reference-bundle, --legacy-root, --outdir, --output-prefix and options
# Outputs: <prefix>.harmonized.tsv.gz (H1), .filtered.tsv.gz, .review.*.tsv.gz, .qc_metrics.json, .qc_steps.tsv, .metadata.yaml in --outdir
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from importlib import metadata as importlib_metadata
from pathlib import Path

import pandas as pd
import yaml


# Path defaults come from environment variables; main() refuses to run if one is still missing.
_DEFAULT_ENV = {
    "input": "GWAS_HARMONISER_DEFAULT_INPUT",
    "mapping": "GWAS_HARMONISER_DEFAULT_MAPPING",
    "study_config": "GWAS_HARMONISER_DEFAULT_STUDY",
    "qc_profile": "GWAS_HARMONISER_DEFAULT_QC",
    "reference_bundle": "GWAS_HARMONISER_DEFAULT_REFERENCE_BUNDLE",
    "legacy_root": "GWAS_HARMONISER_DEFAULT_LEGACY_ROOT",
    "outdir": "GWAS_HARMONISER_DEFAULT_OUTDIR",
}
DEFAULT_INPUT = os.environ.get(_DEFAULT_ENV["input"]) or None
DEFAULT_MAPPING = os.environ.get(_DEFAULT_ENV["mapping"]) or None
DEFAULT_STUDY = os.environ.get(_DEFAULT_ENV["study_config"]) or None
DEFAULT_QC = os.environ.get(_DEFAULT_ENV["qc_profile"]) or None
DEFAULT_REFERENCE_BUNDLE = os.environ.get(_DEFAULT_ENV["reference_bundle"]) or None
DEFAULT_LEGACY_ROOT = os.environ.get(_DEFAULT_ENV["legacy_root"]) or None
DEFAULT_OUTDIR = os.environ.get(_DEFAULT_ENV["outdir"]) or None

# Exit code when input values contradict declared semantics and a human must review them.
ESCALATION_EXIT_CODE = 3

EXTRA_OUTPUT_FIELDS = [
    "output_build",
    "canonical_build",
    "source_build_declared",
    "source_build_assumption",
    "report_chr",
    "report_locus_key",
    "report_variant_key",
    "reference_check_tool",
    "reference_check_ref_seq",
    "liftover_tool",
    "liftover_chain",
    "liftover_from_build",
    "liftover_to_build",
    "liftover_unmapped",
    "gwaslab_status_initial",
    "gwaslab_status_after_basic",
    "gwaslab_status_after_ref",
    "gwaslab_status_after_flip",
    "gwaslab_status_after_liftover",
    "reference_alignment_status",
    "allele_transformation",
    "palindrome_resolution",
    "palindrome_decision",
    "palindrome_reference_af",
    "dbsnp_rsid_grch37",
    "dbsnp_rsid_match_status",
    "dbsnp_review_status",
    "review_buckets",
]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the first canonical GRCh37 harmonization path on the controlled example.")
    parser.add_argument("--input", default=DEFAULT_INPUT)
    parser.add_argument("--mapping", default=DEFAULT_MAPPING)
    parser.add_argument("--study-config", default=DEFAULT_STUDY)
    parser.add_argument("--qc-profile", default=DEFAULT_QC)
    parser.add_argument("--reference-bundle", default=DEFAULT_REFERENCE_BUNDLE)
    parser.add_argument("--legacy-root", default=DEFAULT_LEGACY_ROOT)
    parser.add_argument("--outdir", default=DEFAULT_OUTDIR)
    parser.add_argument("--output-prefix", default="gcst005038-canonical-grch37")
    parser.add_argument(
        "--approved-input-build",
        choices=["GRCh37"],
        default=None,
        help="Build already approved by the external BuildResolutionV1 gate.",
    )
    parser.add_argument(
        "--build-resolution-sha256",
        default=None,
        help="SHA256 of the governing BuildResolutionV1 serialization.",
    )
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument(
        "--palindrome-eaf-rule",
        choices=["on", "off"],
        default=None,
        help="Run-level override of the optional palindrome EAF strand rule (default: QC profile, which is off).",
    )
    return parser


def _palindrome_policy(qc_cfg: dict, run_flag: str | None = None) -> dict:
    """Optional EAF strand rule for palindromes; OFF unless enabled by the run flag or QC profile.

    The run-level flag (--palindrome-eaf-rule on|off) overrides the QC profile; the source of the
    decision is recorded so provenance shows who switched it.
    """
    rule = ((qc_cfg.get("policies") or {}).get("palindrome_eaf_rule") or {})
    if run_flag is not None:
        enabled, source = run_flag == "on", "run_flag"
    else:
        enabled, source = bool(rule.get("enabled", False)), "qc_profile"
    return {
        "enabled": enabled,
        "source": source,
        "maf_threshold": float(rule.get("maf_threshold", 0.42)),
    }


def _scale_contradiction_thresholds(qc_cfg: dict) -> dict:
    """DL-002 thresholds from the QC profile; harmonize_rows defaults apply when absent."""
    thresholds = qc_cfg.get("thresholds", {}) or {}
    selected = {}
    if thresholds.get("pvalue_scale_contradiction_min_fraction") is not None:
        selected["scale_contradiction_min_fraction"] = float(thresholds["pvalue_scale_contradiction_min_fraction"])
    if thresholds.get("pvalue_scale_contradiction_min_count") is not None:
        selected["scale_contradiction_min_count"] = int(thresholds["pvalue_scale_contradiction_min_count"])
    return selected


def _load_reference_bundle(path: str | Path) -> dict:
    with Path(path).open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    return data or {}


def _legacy_imports(legacy_root: str):
    legacy_path = Path(legacy_root)
    if str(legacy_path) not in sys.path:
        sys.path.insert(0, str(legacy_path))

    from gwas_pipeline.config import load_config
    from gwas_pipeline.harmonize import HARMONIZED_FIELDS, PValueScaleError, harmonize_rows
    from gwas_pipeline.gwaslab_bridge import (
        GWASLabStateError,
        classify_reference_status,
        map_corrected_state_by_row_id,
        map_status_by_row_id,
        transformation_counts,
    )
    from gwas_pipeline.io import describe_input, read_table, write_table
    from gwas_pipeline.logging_utils import setup_logger
    from gwas_pipeline.mapping import resolve_mapping
    from gwas_pipeline.metrics import MetricsBundle
    from gwas_pipeline.palindromes import VcfAlleleFrequencyLookup, apply_palindrome_policy
    from gwas_pipeline.qc import QC_STEPS_FIELDS, QCResult, apply_qc, evaluate_drop_gate, evaluate_reference_mismatch_gate
    from gwas_pipeline.utils import slugify, utc_timestamp

    return {
        "load_config": load_config,
        "HARMONIZED_FIELDS": HARMONIZED_FIELDS,
        "harmonize_rows": harmonize_rows,
        "PValueScaleError": PValueScaleError,
        "GWASLabStateError": GWASLabStateError,
        "classify_reference_status": classify_reference_status,
        "map_corrected_state_by_row_id": map_corrected_state_by_row_id,
        "map_status_by_row_id": map_status_by_row_id,
        "transformation_counts": transformation_counts,
        "describe_input": describe_input,
        "read_table": read_table,
        "write_table": write_table,
        "setup_logger": setup_logger,
        "resolve_mapping": resolve_mapping,
        "MetricsBundle": MetricsBundle,
        "VcfAlleleFrequencyLookup": VcfAlleleFrequencyLookup,
        "apply_palindrome_policy": apply_palindrome_policy,
        "QC_STEPS_FIELDS": QC_STEPS_FIELDS,
        "QCResult": QCResult,
        "apply_qc": apply_qc,
        "evaluate_drop_gate": evaluate_drop_gate,
        "evaluate_reference_mismatch_gate": evaluate_reference_mismatch_gate,
        "slugify": slugify,
        "utc_timestamp": utc_timestamp,
    }


def _artifact_paths(outdir: Path, prefix: str) -> dict[str, Path]:
    base = outdir / prefix
    derived_prefix = prefix.replace("canonical-grch37", "derived-grch38")
    if derived_prefix == prefix:
        derived_prefix = f"{prefix}-derived-grch38"
    derived_base = outdir / derived_prefix

    # Append, never with_suffix(): a prefix such as "run-v0.3-..." contains a dot that
    # with_suffix() would treat as an extension and silently truncate.
    def named(path: Path, suffix: str) -> Path:
        return path.with_name(path.name + suffix)

    return {
        "canonical_harmonized_tsv_gz": named(base, ".harmonized.tsv.gz"),
        "canonical_filtered_tsv_gz": named(base, ".filtered.tsv.gz"),
        "derived_harmonized_tsv_gz": named(derived_base, ".harmonized.tsv.gz"),
        "derived_filtered_tsv_gz": named(derived_base, ".filtered.tsv.gz"),
        "qc_metrics_json": named(base, ".qc_metrics.json"),
        "qc_steps_tsv": named(base, ".qc_steps.tsv"),
        "run_log": named(base, ".run.log"),
        "metadata_yaml": named(base, ".metadata.yaml"),
    }


def _string_series(series) -> list[str]:
    return [str(value) if value is not None else "NA" for value in series]


def _build_output_frame(frame, *, output_build: str, liftover_tool: str, liftover_chain: str, liftover_from_build: str, liftover_to_build: str, liftover_unmapped: str):
    built = frame.copy()
    built["output_build"] = output_build
    built["liftover_tool"] = liftover_tool
    built["liftover_chain"] = liftover_chain
    built["liftover_from_build"] = liftover_from_build
    built["liftover_to_build"] = liftover_to_build
    built["liftover_unmapped"] = liftover_unmapped
    return built


def _status_values(series) -> list[str]:
    cleaned = []
    for value in series:
        if value is None:
            cleaned.append("NA")
        else:
            text = str(value)
            cleaned.append("NA" if text.lower() == "nan" else text)
    return sorted(set(cleaned))


def _elapsed_seconds(started: float) -> float:
    return round(time.perf_counter() - started, 3)


def _sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _package_versions(distributions: list[str]) -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in distributions:
        try:
            versions[name] = importlib_metadata.version(name)
        except importlib_metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def _harmonization_runtime_environment() -> dict:
    return {
        "component": "harmonization",
        "python": {
            "version": sys.version.split()[0],
            "executable": sys.executable,
        },
        "python_packages": _package_versions(
            [
                "gwaslab",
                "pandas",
                "PyYAML",
                "pysam",
                "pyfaidx",
            ]
        ),
        "active_cli_tools": {},
        "notes": [
            "Only packages directly used by the current harmonization run path are captured here.",
            "No external CLI tool is active in the validated local harmonization path for this runner.",
        ],
    }


def _clean_rsid_value(value) -> str:
    if value is None:
        return "NA"
    text = str(value).strip()
    if text == "" or text.lower() == "nan" or text == "<NA>":
        return "NA"
    return text


def _clean_text_value(value) -> str:
    if value is None:
        return "NA"
    text = str(value).strip()
    if text == "" or text.lower() == "nan" or text == "<NA>":
        return "NA"
    return text


def _normalize_report_chr_value(value) -> str:
    text = _clean_text_value(value)
    if text == "NA":
        return "NA"
    cleaned = text.upper()
    if cleaned.startswith("CHR"):
        cleaned = cleaned[3:]
    if cleaned == "M":
        return "MT"
    if cleaned in {"X", "Y", "MT"}:
        return cleaned
    if cleaned.isdigit():
        number = int(cleaned)
        if 1 <= number <= 22:
            return str(number)
    return cleaned


def _append_reason(existing, new_reason: str) -> str:
    text = _clean_rsid_value(existing)
    if text == "NA":
        return new_reason
    parts = text.split(";")
    if new_reason in parts:
        return text
    return f"{text};{new_reason}"


def _remove_reason(existing, remove_reason: str) -> str:
    text = _clean_rsid_value(existing)
    if text == "NA":
        return "NA"
    kept = [part for part in text.split(";") if part and part != remove_reason]
    return ";".join(kept) if kept else "NA"


def _append_bucket(existing, new_bucket: str) -> str:
    text = _clean_text_value(existing)
    if text == "NA":
        return new_bucket
    parts = text.split(";")
    if new_bucket in parts:
        return text
    return f"{text};{new_bucket}"


def _bool_text_columns() -> list[str]:
    return [
        "qc_invalid_chr_pos",
        "qc_invalid_alleles",
        "qc_non_biallelic",
        "qc_invalid_pvalue",
        "qc_invalid_effect",
        "qc_missing_se",
        "qc_invalid_se",
        "qc_duplicate_variant",
        "qc_strand_ambiguous",
        "qc_effect_allele_frequency_out_of_bounds",
        "qc_below_min_n_snp",
    ]


def _refresh_qc_status(frame):
    updated = frame.copy()
    bool_text_columns = _bool_text_columns()
    for idx in updated.index:
        dropped_reason = _clean_text_value(updated.at[idx, "qc_dropped_reason"])
        if dropped_reason == "NA":
            updated.at[idx, "qc_passes_filter"] = "true"
            has_flag = any(str(updated.at[idx, column]).lower() == "true" for column in bool_text_columns)
            updated.at[idx, "qc_status"] = "flagged" if has_flag else "pass"
        else:
            updated.at[idx, "qc_passes_filter"] = "false"
            updated.at[idx, "qc_status"] = "failed_filtered"
    return updated


def _report_ready_frame(frame):
    updated = frame.copy()
    updated["report_chr"] = updated["chr"].map(_normalize_report_chr_value)
    pos_text = updated["pos"].astype("string").replace({"<NA>": "NA"}).fillna("NA")
    updated["report_locus_key"] = (
        updated["report_chr"].astype("string").fillna("NA")
        + ":"
        + pos_text
    )
    updated["report_variant_key"] = (
        updated["report_locus_key"]
        + ":"
        + updated["effect_allele"].astype("string").replace({"<NA>": "NA"}).fillna("NA")
        + ":"
        + updated["other_allele"].astype("string").replace({"<NA>": "NA"}).fillna("NA")
    )
    updated["review_buckets"] = updated.get("review_buckets", "NA")
    return updated


def _apply_review_policy(qc_result, qc_result_cls):
    frame = _report_ready_frame(qc_result.harmonized_frame)

    duplicate_mask = frame["qc_duplicate_variant"].astype(str).str.lower() == "true"
    non_biallelic_mask = frame["qc_non_biallelic"].astype(str).str.lower() == "true"
    # Palindromes are reviewed unless the optional EAF rule resolved their strand (audit M1/M2).
    palindrome_resolution = (
        frame["palindrome_resolution"].astype(str)
        if "palindrome_resolution" in frame.columns
        else pd.Series("NA", index=frame.index)
    )
    strand_ambiguous_mask = (frame["qc_strand_ambiguous"].astype(str).str.lower() == "true") & (
        palindrome_resolution != "resolved_eaf"
    )
    reference_mismatch_mask = frame["reference_alignment_status"].astype(str) == "REFERENCE_MISMATCH"
    reference_unresolved_mask = frame["reference_alignment_status"].astype(str).isin(
        ["REFERENCE_AMBIGUOUS", "REFERENCE_NOT_EVALUATED", "REFERENCE_UNSUPPORTED_STATUS"]
    )

    valid_multiallelic_locus = (
        frame["report_chr"].astype(str).ne("NA")
        & frame["pos"].notna()
        & frame["effect_allele"].astype(str).str.len().eq(1)
        & frame["other_allele"].astype(str).str.len().eq(1)
    )
    allele_pair = (
        frame["effect_allele"].astype("string").fillna("NA")
        + ">"
        + frame["other_allele"].astype("string").fillna("NA")
    )
    multiallelic_locus_counts = allele_pair.where(valid_multiallelic_locus).groupby(frame["report_locus_key"]).transform("nunique")
    multiallelic_locus_mask = valid_multiallelic_locus & multiallelic_locus_counts.fillna(0).gt(1)
    multiallelic_style_mask = non_biallelic_mask | multiallelic_locus_mask

    for idx in frame.index[duplicate_mask]:
        frame.at[idx, "review_buckets"] = _append_bucket(frame.at[idx, "review_buckets"], "review_duplicate_variant")
    for idx in frame.index[multiallelic_style_mask]:
        frame.at[idx, "review_buckets"] = _append_bucket(frame.at[idx, "review_buckets"], "review_multiallelic_style")
    for idx in frame.index[strand_ambiguous_mask]:
        frame.at[idx, "review_buckets"] = _append_bucket(frame.at[idx, "review_buckets"], "review_strand_ambiguous")
    for idx in frame.index[reference_mismatch_mask]:
        frame.at[idx, "review_buckets"] = _append_bucket(frame.at[idx, "review_buckets"], "reference_mismatch")
    for idx in frame.index[reference_unresolved_mask]:
        frame.at[idx, "review_buckets"] = _append_bucket(frame.at[idx, "review_buckets"], "review_reference_unresolved")

    for idx in frame.index[duplicate_mask]:
        frame.at[idx, "qc_dropped_reason"] = _append_reason(
            frame.at[idx, "qc_dropped_reason"], "duplicate_requires_review"
        )
    for idx in frame.index[multiallelic_style_mask]:
        frame.at[idx, "qc_dropped_reason"] = _append_reason(
            frame.at[idx, "qc_dropped_reason"], "multiallelic_requires_review"
        )
    for idx in frame.index[strand_ambiguous_mask]:
        frame.at[idx, "qc_dropped_reason"] = _append_reason(
            frame.at[idx, "qc_dropped_reason"], "palindromic_ambiguous"
        )
    for idx in frame.index[reference_mismatch_mask]:
        frame.at[idx, "qc_dropped_reason"] = _append_reason(
            frame.at[idx, "qc_dropped_reason"], "reference_mismatch"
        )
    for idx in frame.index[reference_unresolved_mask]:
        frame.at[idx, "qc_dropped_reason"] = _append_reason(
            frame.at[idx, "qc_dropped_reason"], "reference_status_requires_review"
        )

    frame = _refresh_qc_status(frame)
    filtered_frame = frame.loc[frame["qc_passes_filter"].astype(str).str.lower() == "true"].copy()

    qc_steps = qc_result.qc_steps.copy()
    qc_steps.loc[len(qc_steps)] = {
        "step_order": int(qc_steps["step_order"].max()) + 1,
        "step": "duplicate_review_policy",
        "action": "human_review_exclude_filtered",
        "rows_considered": int(duplicate_mask.sum()),
        "rows_flagged": int(duplicate_mask.sum()),
        "rows_excluded": int(duplicate_mask.sum()),
        "rows_remaining": int(len(filtered_frame)),
        "policy": "Exact duplicate canonical variant records are retained in the harmonized artifact, excluded from the analysis-ready filtered artifact, and emitted for review.",
    }
    qc_steps.loc[len(qc_steps)] = {
        "step_order": int(qc_steps["step_order"].max()) + 1,
        "step": "multiallelic_style_review",
        "action": "human_review_exclude_filtered",
        "rows_considered": int(len(frame)),
        "rows_flagged": int(multiallelic_style_mask.sum()),
        "rows_excluded": int(multiallelic_style_mask.sum()),
        "rows_remaining": int(len(filtered_frame)),
        "policy": "Multiallelic-style records are not coerced to biallelic form; they are retained only in the harmonized/review artifacts and excluded from the analysis-ready filtered artifact.",
    }
    qc_steps.loc[len(qc_steps)] = {
        "step_order": int(qc_steps["step_order"].max()) + 1,
        "step": "strand_ambiguous_review",
        "action": "human_review_exclude_filtered",
        "rows_considered": int(len(frame)),
        "rows_flagged": int(strand_ambiguous_mask.sum()),
        "rows_excluded": int(strand_ambiguous_mask.sum()),
        "rows_remaining": int(len(filtered_frame)),
        "policy": "Palindromic allele pairs are retained only in harmonized/review artifacts and excluded from the analysis-ready filtered artifact unless a future validated frequency policy resolves orientation.",
    }
    qc_steps.loc[len(qc_steps)] = {
        "step_order": int(qc_steps["step_order"].max()) + 1,
        "step": "reference_alignment_policy",
        "action": "fail_closed_or_human_review",
        "rows_considered": int(len(frame)),
        "rows_flagged": int((reference_mismatch_mask | reference_unresolved_mask).sum()),
        "rows_excluded": int((reference_mismatch_mask | reference_unresolved_mask).sum()),
        "rows_remaining": int(len(filtered_frame)),
        "policy": "Reference mismatch is excluded and causes integration failure; unresolved reference status is excluded pending human review.",
    }

    summary = dict(qc_result.summary)
    summary["qc_passed_rows"] = int(len(filtered_frame))
    summary["qc_excluded_rows"] = int(len(frame) - len(filtered_frame))
    summary["qc_flagged_rows"] = int(
        ((frame["qc_passes_filter"].astype(str).str.lower() == "true") & (frame["qc_status"].astype(str) == "flagged")).sum()
    )
    summary["duplicate_variant_count"] = int(duplicate_mask.sum())
    summary["duplicate_variant_retained_count"] = int(
        (duplicate_mask & (frame["qc_passes_filter"].astype(str).str.lower() == "true")).sum()
    )
    summary["duplicate_variant_restored_count"] = 0
    summary["multiallelic_style_count"] = int(multiallelic_style_mask.sum())
    summary["multiallelic_locus_count"] = int(frame.loc[multiallelic_locus_mask, "report_locus_key"].nunique())
    summary["multiallelic_style_retained_count"] = int(
        (multiallelic_style_mask & (frame["qc_passes_filter"].astype(str).str.lower() == "true")).sum()
    )
    summary["multiallelic_style_restored_count"] = 0
    summary["strand_ambiguous_review_count"] = int(strand_ambiguous_mask.sum())
    summary["reference_mismatch_count"] = int(reference_mismatch_mask.sum())
    summary["reference_unresolved_count"] = int(reference_unresolved_mask.sum())

    review_masks = {
        "dbsnp_mismatch": frame["dbsnp_rsid_match_status"].astype(str) == "mismatch",
        "dbsnp_no_match": frame["dbsnp_rsid_match_status"].astype(str) == "no_match",
        "duplicate_variant": duplicate_mask,
        "multiallelic_style": multiallelic_style_mask,
        "strand_ambiguous": strand_ambiguous_mask,
        "reference_mismatch": reference_mismatch_mask,
        "reference_unresolved": reference_unresolved_mask,
    }
    review_counts = {f"{bucket}_count": int(mask.sum()) for bucket, mask in review_masks.items()}
    summary.update(review_counts)

    return qc_result_cls(
        harmonized_frame=frame,
        filtered_frame=filtered_frame,
        qc_steps=qc_steps,
        summary=summary,
    )


def _effect_semantics_summary(resolved_mapping, harmonization_summary):
    source_column = resolved_mapping.columns.get("beta") or resolved_mapping.columns.get("odds_ratio") or "unknown"
    return {
        "primary_effect_field_v1": "beta",
        "primary_effect_role": "signed effect estimate aligned to effect_allele",
        "beta_derivation_rule": "Use mapped beta when present; if beta is missing and odds_ratio is present and > 0, derive beta = log(odds_ratio).",
        "odds_ratio_role": "auxiliary original effect field retained when supplied by the source",
        "source_effect_column_precedence": source_column,
        "used_odds_ratio_count": int(harmonization_summary.get("used_odds_ratio_count", 0)),
    }


def _frequency_semantics_summary(resolved_mapping):
    return {
        "primary_frequency_field_v1": "effect_allele_frequency",
        "frequency_role": "effect allele frequency aligned to effect_allele after local normalization",
        "source_frequency_column": resolved_mapping.columns.get("effect_allele_frequency"),
    }


def _top_hits_snapshot(frame, limit: int = 10):
    sortable = frame.copy()
    sortable["pvalue_numeric"] = pd.to_numeric(sortable["pvalue"], errors="coerce")
    top = sortable.loc[sortable["pvalue_numeric"].notna()].sort_values(["pvalue_numeric", "report_chr", "pos"]).head(limit)
    hits = []
    for row in top.itertuples(index=False):
        hits.append(
            {
                "snp_id": _clean_text_value(getattr(row, "snp_id")),
                "report_chr": _clean_text_value(getattr(row, "report_chr")),
                "pos": None if pd.isna(getattr(row, "pos")) else int(getattr(row, "pos")),
                "effect_allele": _clean_text_value(getattr(row, "effect_allele")),
                "other_allele": _clean_text_value(getattr(row, "other_allele")),
                "pvalue": None if pd.isna(getattr(row, "pvalue_numeric")) else float(getattr(row, "pvalue_numeric")),
                "beta": None if pd.isna(getattr(row, "beta")) else float(getattr(row, "beta")),
                "effect_allele_frequency": None
                if pd.isna(getattr(row, "effect_allele_frequency"))
                else float(getattr(row, "effect_allele_frequency")),
                "dbsnp_rsid_match_status": _clean_text_value(getattr(row, "dbsnp_rsid_match_status")),
            }
        )
    return hits


def _review_bucket_definitions():
    return {
        "dbsnp_mismatch": {
            "inclusion_rule": "dbsnp_rsid_match_status == mismatch on canonical GRCh37 output",
            "harmonized_output": "retain",
            "filtered_output": "exclude",
            "review_label": "review_mismatch",
        },
        "dbsnp_no_match": {
            "inclusion_rule": "dbsnp_rsid_match_status == no_match on canonical GRCh37 output",
            "harmonized_output": "retain",
            "filtered_output": "exclude",
            "review_label": "review_no_match",
        },
        "derived_liftover_unmapped": {
            "inclusion_rule": "gwaslab_status_after_liftover == UNMAPPED_LIFTOVER on derived GRCh38 output",
            "harmonized_output": "retain",
            "filtered_output": "exclude",
            "review_label": "review_liftover_unmapped",
        },
        "duplicate_variant": {
            "inclusion_rule": "Exact duplicate report_variant_key values within canonical harmonized output",
            "harmonized_output": "retain",
            "filtered_output": "exclude pending review",
            "review_label": "review_duplicate_variant",
        },
        "multiallelic_style": {
            "inclusion_rule": "Rows flagged qc_non_biallelic or loci with more than one distinct allele pair at the same report_locus_key",
            "harmonized_output": "retain",
            "filtered_output": "exclude pending review",
            "review_label": "review_multiallelic_style",
        },
        "strand_ambiguous": {
            "inclusion_rule": "palindromic (qc_strand_ambiguous == true) and palindrome_resolution != resolved_eaf",
            "harmonized_output": "retain",
            "filtered_output": "exclude pending review",
            "review_label": "review_strand_ambiguous",
        },
        "reference_mismatch": {
            "inclusion_rule": "reference_alignment_status == REFERENCE_MISMATCH",
            "harmonized_output": "retain for audit",
            "filtered_output": "exclude and fail integration",
            "review_label": "reference_mismatch",
        },
        "reference_unresolved": {
            "inclusion_rule": "reference alignment is ambiguous, not evaluated, or unsupported",
            "harmonized_output": "retain for audit",
            "filtered_output": "exclude pending review",
            "review_label": "review_reference_unresolved",
        },
    }


def _write_review_table(path: Path, frame, columns):
    from gwas_pipeline.io import write_gzip_tsv

    write_gzip_tsv(path, frame.loc[:, columns])


def _apply_dbsnp_policy(qc_result, qc_result_cls):
    frame = qc_result.harmonized_frame.copy()
    dbsnp_status = frame["dbsnp_rsid_match_status"].astype("string")
    review_status = pd.Series("none", index=frame.index, dtype="string")
    review_status.loc[dbsnp_status == "mismatch"] = "review_mismatch"
    review_status.loc[dbsnp_status == "no_match"] = "review_no_match"
    frame["dbsnp_review_status"] = review_status

    keep_before = frame["qc_passes_filter"].astype(str).str.lower() == "true"
    disqualify = dbsnp_status.isin(["mismatch", "no_match"])
    newly_excluded = keep_before & disqualify

    frame.loc[disqualify, "qc_passes_filter"] = "false"
    frame.loc[disqualify, "qc_status"] = "failed_filtered"

    mismatch_mask = dbsnp_status == "mismatch"
    no_match_mask = dbsnp_status == "no_match"
    backfilled_mask = dbsnp_status == "backfilled"
    for idx in frame.index[mismatch_mask]:
        frame.at[idx, "qc_dropped_reason"] = _append_reason(frame.at[idx, "qc_dropped_reason"], "dbsnp_mismatch")
    for idx in frame.index[no_match_mask]:
        frame.at[idx, "qc_dropped_reason"] = _append_reason(frame.at[idx, "qc_dropped_reason"], "dbsnp_no_match")

    bool_text_columns = _bool_text_columns()
    for idx in frame.index[backfilled_mask]:
        frame.at[idx, "qc_missing_core"] = "false"
        frame.at[idx, "qc_dropped_reason"] = _remove_reason(frame.at[idx, "qc_dropped_reason"], "missing_core_fields")
        still_failing = _clean_rsid_value(frame.at[idx, "qc_dropped_reason"]) != "NA"
        if still_failing:
            frame.at[idx, "qc_passes_filter"] = "false"
            frame.at[idx, "qc_status"] = "failed_filtered"
            continue
        frame.at[idx, "qc_passes_filter"] = "true"
        has_flag = any(str(frame.at[idx, column]).lower() == "true" for column in bool_text_columns)
        frame.at[idx, "qc_status"] = "flagged" if has_flag else "pass"

    filtered_frame = frame.loc[frame["qc_passes_filter"].astype(str).str.lower() == "true"].copy()
    qc_steps = qc_result.qc_steps.copy()
    qc_steps.loc[len(qc_steps)] = {
        "step_order": int(qc_steps["step_order"].max()) + 1,
        "step": "dbsnp_match_policy",
        "action": "drop_filtered_output",
        "rows_considered": int(keep_before.sum()),
        "rows_flagged": int(disqualify.sum()),
        "rows_excluded": int(newly_excluded.sum()),
        "rows_remaining": int(len(filtered_frame)),
        "policy": "Rows with dbsnp_rsid_match_status mismatch or no_match are retained in harmonized output but excluded from filtered output.",
    }

    summary = dict(qc_result.summary)
    summary["qc_passed_rows"] = int(len(filtered_frame))
    summary["qc_excluded_rows"] = int(len(frame) - len(filtered_frame))
    summary["qc_flagged_rows"] = int(
        ((frame["qc_passes_filter"].astype(str).str.lower() == "true") & (frame["qc_status"].astype(str) == "flagged")).sum()
    )
    summary["dbsnp_confirmed_count"] = int((dbsnp_status == "confirmed").sum())
    summary["dbsnp_mismatch_count"] = int(mismatch_mask.sum())
    summary["dbsnp_backfilled_count"] = int(backfilled_mask.sum())
    summary["dbsnp_no_match_count"] = int(no_match_mask.sum())
    summary["dbsnp_review_count"] = int(disqualify.sum())

    return qc_result_cls(
        harmonized_frame=frame,
        filtered_frame=filtered_frame,
        qc_steps=qc_steps,
        summary=summary,
    )


def main() -> int:
    total_started = time.perf_counter()
    args = build_parser().parse_args()
    missing = [
        f"--{dest.replace('_', '-')} (or {env})" for dest, env in _DEFAULT_ENV.items() if getattr(args, dest) is None
    ]
    if missing:
        build_parser().error("missing required path argument(s): " + ", ".join(missing))
    legacy = _legacy_imports(args.legacy_root)

    from gwaslab import Sumstats

    outdir = Path(args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    output_prefix = legacy["slugify"](args.output_prefix)
    artifacts = _artifact_paths(outdir, output_prefix)
    logger = legacy["setup_logger"](artifacts["run_log"], verbose=args.verbose)

    started_at = legacy["utc_timestamp"]()
    input_exists, input_size_bytes = legacy["describe_input"](args.input)
    bundle = _load_reference_bundle(args.reference_bundle)
    grch37_fasta = str(bundle["grch37"]["fasta"]["path"])
    grch37_dbsnp = str(bundle["grch37"]["dbsnp"]["path"])
    grch37_to_grch38_chain = str(bundle["chains"]["grch37_to_grch38"]["path"])

    if not input_exists:
        raise FileNotFoundError(f"Input file not found: {args.input}")

    mapping_cfg = legacy["load_config"](args.mapping)
    study_cfg = legacy["load_config"](args.study_config)
    qc_cfg = legacy["load_config"](args.qc_profile)

    metrics = legacy["MetricsBundle"](run_id=f"{output_prefix}_{started_at.replace(':', '').replace('-', '')}", started_at_utc=started_at)
    metrics.add_stage(
        "canonical_grch37_bootstrap",
        "started",
        {
            "input_path": str(Path(args.input).resolve()),
            "output_dir": str(outdir),
            "reference_bundle": str(Path(args.reference_bundle).resolve()),
            "canonical_build": "GRCh37",
        },
    )

    logger.info("Starting canonical GRCh37 implementation run")
    logger.info("Input path: %s", Path(args.input).resolve())
    logger.info("Input size (bytes): %s", input_size_bytes)
    logger.info("Reference bundle: %s", Path(args.reference_bundle).resolve())
    logger.info("GRCh37 FASTA: %s", grch37_fasta)
    stage_timings = {}

    stage_started = time.perf_counter()
    input_columns, input_frame = legacy["read_table"](args.input, delimiter=mapping_cfg.get("delimiter"))
    resolved_mapping = legacy["resolve_mapping"](mapping_cfg, input_columns)
    stage_timings["input_read_mapping_seconds"] = _elapsed_seconds(stage_started)
    metrics.add_stage(
        "input_ingestion",
        "completed",
        {"input_columns": input_columns, "input_row_count": int(len(input_frame))},
    )

    stage_started = time.perf_counter()
    try:
        harmonization = legacy["harmonize_rows"](
            input_frame,
            resolved_mapping.columns,
            study_cfg,
            source_file=Path(args.input).name,
            pvalue_scale=resolved_mapping.pvalue_scale,
            **_scale_contradiction_thresholds(qc_cfg),
        )
    except legacy["PValueScaleError"] as escalation:
        # Values contradict the declared p-value scale: stop before any artifact is written
        # and hand a structured escalation to the caller instead of dropping rows (audit C3).
        payload = {
            **escalation.to_dict(),
            "input_path": str(Path(args.input).resolve()),
            "input_sha256": _sha256_file(args.input),
            "mapping_path": str(Path(args.mapping).resolve()),
            "created_at_utc": legacy["utc_timestamp"](),
        }
        escalation_path = outdir / f"{output_prefix}.escalation.json"
        escalation_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        logger.error("Escalation %s written to %s: %s", escalation.code, escalation_path, escalation)
        return ESCALATION_EXIT_CODE
    stage_timings["tabular_normalization_seconds"] = _elapsed_seconds(stage_started)
    work = harmonization.frame.copy()
    source_build_declared = str(args.approved_input_build or study_cfg.get("genome_build", "unknown"))
    source_build_assumption = "not_required" if args.approved_input_build else "GRCh37"
    work["output_build"] = "GRCh37"
    work["canonical_build"] = "GRCh37"
    work["source_build_declared"] = source_build_declared
    work["source_build_assumption"] = source_build_assumption
    work["reference_check_tool"] = "GWASLab.check_ref"
    work["reference_check_ref_seq"] = grch37_fasta
    work["liftover_tool"] = "not_applied"
    work["liftover_chain"] = "not_applied"
    work["liftover_from_build"] = "not_applied"
    work["liftover_to_build"] = "not_applied"
    work["liftover_unmapped"] = "not_applied"
    work["dbsnp_rsid_grch37"] = "NA"
    work["dbsnp_rsid_match_status"] = "not_run"
    metrics.add_stage("local_normalization", "completed", harmonization.summary)

    sumstats_kwargs = {
        "snpid": "source_row_id",
        "chrom": "chr",
        "pos": "pos",
        "ea": "effect_allele",
        "nea": "other_allele",
        "eaf": "effect_allele_frequency",
        "beta": "beta",
        "se": "se",
        "z": "zscore",
        "p": "pvalue",
        "study": str(input_frame["study_accession"].iloc[0]) if "study_accession" in input_frame.columns else "GCST005038",
        "trait": str(input_frame["trait"].iloc[0]) if "trait" in input_frame.columns else str(study_cfg.get("phenotype_name", "Trait_1")),
        "build": "19",
        "verbose": False,
    }
    if work["odds_ratio"].astype(str).ne("NA").any():
        sumstats_kwargs["OR"] = "odds_ratio"
    sumstats = Sumstats(
        work.copy(),
        **sumstats_kwargs,
    )
    stage_started = time.perf_counter()
    work = legacy["map_status_by_row_id"](
        work, sumstats.data, target_column="gwaslab_status_initial"
    )
    sumstats.basic_check(verbose=False)
    work = legacy["map_status_by_row_id"](
        work, sumstats.data, target_column="gwaslab_status_after_basic"
    )
    sumstats.check_ref(grch37_fasta, verbose=False)
    work = legacy["map_status_by_row_id"](
        work, sumstats.data, target_column="gwaslab_status_after_ref"
    )
    work["reference_alignment_status"] = work["gwaslab_status_after_ref"].map(
        legacy["classify_reference_status"]
    )
    # DL-005: I/D-coded indels have no sequence to check; never report them as reference mismatches.
    indel_id_coded = (
        work["effect_allele"].astype(str).str.upper().isin({"I", "D"})
        & work["other_allele"].astype(str).str.upper().isin({"I", "D"})
    )
    work.loc[indel_id_coded, "reference_alignment_status"] = "INDEL_ID_CODING"
    # check_ref classifies reference orientation. It does not alter alleles or
    # allele-specific statistics. Apply GWASLab's supported correction exactly
    # once, then map the corrected authoritative state back by source_row_id.
    before_correction = work.copy()
    sumstats.flip_allele_stats(verbose=False)
    work = legacy["map_corrected_state_by_row_id"](work, sumstats.data)
    # GWASLab's correction of a palindromic SNP is a strand guess: replace it with the
    # deterministic palindrome policy, computed from the original values (audit M1/M2).
    palindrome_policy = _palindrome_policy(qc_cfg, args.palindrome_eaf_rule)
    reference_lookup = None
    if palindrome_policy["enabled"]:
        af_path = Path(str(((bundle.get("grch37") or {}).get("af") or {}).get("path", "")))
        if not af_path.is_file():
            raise FileNotFoundError(
                "palindrome_eaf_rule is enabled but the reference bundle has no readable grch37.af VCF"
            )
        reference_lookup = legacy["VcfAlleleFrequencyLookup"](af_path)
        logger.info("Palindrome EAF rule enabled (maf_threshold=%s, reference AF=%s)", palindrome_policy["maf_threshold"], af_path)
    work, palindrome_summary = legacy["apply_palindrome_policy"](
        before_correction,
        work,
        enabled=palindrome_policy["enabled"],
        maf_threshold=palindrome_policy["maf_threshold"],
        reference_lookup=reference_lookup,
    )
    for row in work.loc[work["palindrome_resolution"] != "not_palindromic"].itertuples():
        logger.info(
            "Palindrome %s %s:%s %s/%s -> %s (%s, reference_af=%s)",
            row.source_row_id, row.chr, row.pos, row.effect_allele, row.other_allele,
            row.palindrome_resolution, row.palindrome_decision, row.palindrome_reference_af,
        )
    metrics.add_stage("palindrome_policy", "completed", {**palindrome_policy, **palindrome_summary})
    work["gwaslab_status_after_liftover"] = "not_applied"
    stage_timings["canonical_grch37_reference_seconds"] = _elapsed_seconds(stage_started)
    metrics.add_stage(
        "gwaslab_reference_check",
        "completed",
        {
            "reference_check_tool": "GWASLab.check_ref",
            "status_initial": sorted(set(work["gwaslab_status_initial"])),
            "status_after_basic": sorted(set(work["gwaslab_status_after_basic"])),
            "status_after_ref": sorted(set(work["gwaslab_status_after_ref"])),
            "status_after_flip": sorted(set(work["gwaslab_status_after_flip"])),
            "transformations": legacy["transformation_counts"](work).to_dict(),
            "source_build_declared": source_build_declared,
            "source_build_assumption": source_build_assumption,
        },
    )

    stage_started = time.perf_counter()
    sumstats.assign_rsid(ref_rsid_vcf=grch37_dbsnp, verbose=False)
    dbsnp_annotation = sumstats.data[["SNPID", "rsID"]].copy().rename(columns={"SNPID": "source_row_id", "rsID": "dbsnp_rsid_grch37"})
    dbsnp_annotation["dbsnp_rsid_grch37"] = dbsnp_annotation["dbsnp_rsid_grch37"].map(_clean_rsid_value)
    work = work.drop(columns=["dbsnp_rsid_grch37", "dbsnp_rsid_match_status"], errors="ignore").merge(
        dbsnp_annotation, on="source_row_id", how="left", validate="one_to_one", sort=False
    )
    work["dbsnp_rsid_grch37"] = work["dbsnp_rsid_grch37"].map(_clean_rsid_value)
    work["dbsnp_rsid_match_status"] = "no_match"
    snp_id_clean = work["snp_id"].map(_clean_rsid_value)
    dbsnp_clean = work["dbsnp_rsid_grch37"].map(_clean_rsid_value)
    confirmed_mask = (dbsnp_clean != "NA") & (snp_id_clean != "NA") & (dbsnp_clean == snp_id_clean)
    mismatch_mask = (dbsnp_clean != "NA") & (snp_id_clean != "NA") & (dbsnp_clean != snp_id_clean)
    backfilled_mask = (dbsnp_clean != "NA") & (snp_id_clean == "NA")
    work.loc[confirmed_mask, "dbsnp_rsid_match_status"] = "confirmed"
    work.loc[mismatch_mask, "dbsnp_rsid_match_status"] = "mismatch"
    work.loc[backfilled_mask, "dbsnp_rsid_match_status"] = "backfilled"
    work.loc[confirmed_mask, "canonical_rsid"] = dbsnp_clean.loc[confirmed_mask]
    work.loc[confirmed_mask, "identifier_source"] = "dbSNP_GRCh37_confirmed"
    work.loc[backfilled_mask, "canonical_rsid"] = dbsnp_clean.loc[backfilled_mask]
    work.loc[backfilled_mask, "snp_id"] = dbsnp_clean.loc[backfilled_mask]
    work.loc[backfilled_mask, "identifier_source"] = "dbSNP_GRCh37_backfill"
    work.loc[backfilled_mask, "rsid_backfilled"] = "true"
    work.loc[mismatch_mask, "canonical_rsid"] = "NA"
    work.loc[mismatch_mask, "identifier_source"] = "input_dbSNP_conflict"
    dbsnp_summary = {
        "dbsnp_reference_vcf": grch37_dbsnp,
        "confirmed_count": int((work["dbsnp_rsid_match_status"] == "confirmed").sum()),
        "mismatch_count": int((work["dbsnp_rsid_match_status"] == "mismatch").sum()),
        "backfilled_count": int((work["dbsnp_rsid_match_status"] == "backfilled").sum()),
        "no_match_count": int((work["dbsnp_rsid_match_status"] == "no_match").sum()),
    }
    stage_timings["dbsnp_annotation_seconds"] = _elapsed_seconds(stage_started)
    metrics.add_stage("dbsnp_annotation", "completed", dbsnp_summary)

    qc_result = legacy["apply_qc"](work, qc_cfg)
    qc_result = _apply_dbsnp_policy(qc_result, legacy["QCResult"])
    qc_result = _apply_review_policy(qc_result, legacy["QCResult"])
    # DL-003: excluded-variant gate over all input rows; palindromes are reported separately.
    max_excluded_fraction = (qc_cfg.get("thresholds", {}) or {}).get("max_excluded_fraction")
    drop_gate = legacy["evaluate_drop_gate"](
        qc_result.harmonized_frame,
        **({"max_excluded_fraction": float(max_excluded_fraction)} if max_excluded_fraction is not None else {}),
    )
    qc_result.summary["drop_gate"] = drop_gate
    max_mismatch_fraction = (qc_cfg.get("thresholds", {}) or {}).get("max_snv_reference_mismatch_fraction")
    mismatch_gate = legacy["evaluate_reference_mismatch_gate"](
        qc_result.harmonized_frame,
        **({"max_fraction": float(max_mismatch_fraction)} if max_mismatch_fraction is not None else {}),
    )
    qc_result.summary["reference_mismatch_gate"] = mismatch_gate
    metrics.add_stage(
        "reference_mismatch_gate", "requires_review" if mismatch_gate["requires_review"] else "passed", mismatch_gate
    )
    if mismatch_gate["requires_review"]:
        logger.warning(
            "SNV reference mismatches: %s of %s rows (%.2f%% > %.2f%%); possible build or strand problem",
            mismatch_gate["snv_reference_mismatch_rows"], mismatch_gate["total_rows"],
            100 * mismatch_gate["snv_reference_mismatch_fraction"], 100 * mismatch_gate["max_fraction"],
        )
    metrics.add_stage("drop_gate", "requires_review" if drop_gate["requires_review"] else "passed", drop_gate)
    if drop_gate["requires_review"]:
        logger.warning(
            "Drop gate: %.2f%% of variants excluded (> %.2f%%); requires review. By reason: %s; palindromes quarantined: %s",
            100 * drop_gate["excluded_fraction"], 100 * drop_gate["max_excluded_fraction"],
            drop_gate["excluded_by_reason"], drop_gate["palindromic_quarantined_rows"],
        )
    metrics.add_stage("qc_filtering", "completed", qc_result.summary)

    stage_started = time.perf_counter()
    sumstats.liftover(to_build="38", from_build="19", chain_path=grch37_to_grch38_chain)
    lifted = sumstats.data[["SNPID", "CHR", "POS", "STATUS"]].copy()
    lifted = lifted.rename(
        columns={
            "SNPID": "source_row_id",
            "CHR": "chr",
            "POS": "pos",
            "STATUS": "gwaslab_status_after_liftover",
        }
    )
    lifted["gwaslab_status_after_liftover"] = _string_series(lifted["gwaslab_status_after_liftover"])

    derived_harmonized = qc_result.harmonized_frame.drop(
        columns=[
            "chr",
            "pos",
            "output_build",
            "liftover_tool",
            "liftover_chain",
            "liftover_from_build",
            "liftover_to_build",
            "liftover_unmapped",
            "gwaslab_status_after_liftover",
        ],
        errors="ignore",
    ).merge(lifted, on="source_row_id", how="left", validate="one_to_one", sort=False)
    unmapped_mask = derived_harmonized["pos"].isna() | derived_harmonized["chr"].isna()
    derived_harmonized.loc[unmapped_mask, "gwaslab_status_after_liftover"] = "UNMAPPED_LIFTOVER"
    derived_harmonized.loc[unmapped_mask, "qc_passes_filter"] = "false"
    derived_harmonized.loc[unmapped_mask, "qc_status"] = "failed_filtered"
    if "review_buckets" not in derived_harmonized.columns:
        derived_harmonized["review_buckets"] = "NA"
    for idx in derived_harmonized.index[unmapped_mask]:
        derived_harmonized.at[idx, "review_buckets"] = _append_bucket(
            derived_harmonized.at[idx, "review_buckets"], "review_liftover_unmapped"
        )
    existing_drop_reason = derived_harmonized.loc[unmapped_mask, "qc_dropped_reason"].astype(str)
    derived_harmonized.loc[unmapped_mask, "qc_dropped_reason"] = existing_drop_reason.where(
        existing_drop_reason.str.lower().ne("na") & existing_drop_reason.ne(""),
        "liftover_unmapped",
    )
    derived_harmonized = _report_ready_frame(derived_harmonized)
    liftover_unmapped_count = int(derived_harmonized["pos"].isna().sum())
    derived_harmonized = _build_output_frame(
        derived_harmonized,
        output_build="GRCh38",
        liftover_tool="GWASLab.liftover",
        liftover_chain=grch37_to_grch38_chain,
        liftover_from_build="GRCh37",
        liftover_to_build="GRCh38",
        liftover_unmapped=str(liftover_unmapped_count),
    )
    derived_filtered = derived_harmonized[
        derived_harmonized["qc_passes_filter"].astype(str).str.lower() == "true"
    ].copy()
    stage_timings["derived_grch38_liftover_seconds"] = _elapsed_seconds(stage_started)
    metrics.add_stage(
        "grch38_liftover",
        "completed",
        {
            "liftover_tool": "GWASLab.liftover",
            "chain_path": grch37_to_grch38_chain,
            "from_build": "GRCh37",
            "to_build": "GRCh38",
            "lifted_row_count": int(len(derived_harmonized)),
            "unmapped_row_count": liftover_unmapped_count,
            "status_after_liftover": _status_values(derived_harmonized["gwaslab_status_after_liftover"]),
        },
    )

    output_fields = legacy["HARMONIZED_FIELDS"] + EXTRA_OUTPUT_FIELDS
    canonical_harmonized = _build_output_frame(
        qc_result.harmonized_frame,
        output_build="GRCh37",
        liftover_tool="not_applied",
        liftover_chain="not_applied",
        liftover_from_build="not_applied",
        liftover_to_build="not_applied",
        liftover_unmapped="not_applied",
    )
    canonical_filtered = _build_output_frame(
        qc_result.filtered_frame,
        output_build="GRCh37",
        liftover_tool="not_applied",
        liftover_chain="not_applied",
        liftover_from_build="not_applied",
        liftover_to_build="not_applied",
        liftover_unmapped="not_applied",
    )
    output_fields = legacy["HARMONIZED_FIELDS"] + EXTRA_OUTPUT_FIELDS

    canonical_review_masks = {
        "dbsnp_mismatch": canonical_harmonized["dbsnp_rsid_match_status"].astype(str) == "mismatch",
        "dbsnp_no_match": canonical_harmonized["dbsnp_rsid_match_status"].astype(str) == "no_match",
        "duplicate_variant": canonical_harmonized["qc_duplicate_variant"].astype(str).str.lower() == "true",
        "multiallelic_style": canonical_harmonized["review_buckets"].astype(str).str.contains("review_multiallelic_style", regex=False),
        "strand_ambiguous": canonical_harmonized["review_buckets"].astype(str).str.contains("review_strand_ambiguous", regex=False),
        "reference_mismatch": canonical_harmonized["reference_alignment_status"].astype(str) == "REFERENCE_MISMATCH",
        "reference_unresolved": canonical_harmonized["reference_alignment_status"].astype(str).isin(
            ["REFERENCE_AMBIGUOUS", "REFERENCE_NOT_EVALUATED", "REFERENCE_UNSUPPORTED_STATUS"]
        ),
    }
    derived_review_masks = {
        "derived_liftover_unmapped": derived_harmonized["gwaslab_status_after_liftover"].astype(str) == "UNMAPPED_LIFTOVER",
    }
    review_table_paths = {
        "dbsnp_mismatch": artifacts["metadata_yaml"].with_name(f"{output_prefix}.review.dbsnp_mismatch.tsv.gz"),
        "dbsnp_no_match": artifacts["metadata_yaml"].with_name(f"{output_prefix}.review.dbsnp_no_match.tsv.gz"),
        "duplicate_variant": artifacts["metadata_yaml"].with_name(f"{output_prefix}.review.duplicate_variant.tsv.gz"),
        "multiallelic_style": artifacts["metadata_yaml"].with_name(f"{output_prefix}.review.multiallelic_style.tsv.gz"),
        "strand_ambiguous": artifacts["metadata_yaml"].with_name(f"{output_prefix}.review.strand_ambiguous.tsv.gz"),
        "reference_mismatch": artifacts["metadata_yaml"].with_name(f"{output_prefix}.review.reference_mismatch.tsv.gz"),
        "reference_unresolved": artifacts["metadata_yaml"].with_name(f"{output_prefix}.review.reference_unresolved.tsv.gz"),
        "derived_liftover_unmapped": artifacts["metadata_yaml"].with_name(f"{output_prefix}.review.derived_liftover_unmapped.tsv.gz"),
    }
    stage_started = time.perf_counter()
    legacy["write_table"](artifacts["canonical_harmonized_tsv_gz"], canonical_harmonized, output_fields)
    legacy["write_table"](artifacts["canonical_filtered_tsv_gz"], canonical_filtered, output_fields)
    legacy["write_table"](artifacts["derived_harmonized_tsv_gz"], derived_harmonized, output_fields)
    legacy["write_table"](artifacts["derived_filtered_tsv_gz"], derived_filtered, output_fields)
    legacy["write_table"](artifacts["qc_steps_tsv"], qc_result.qc_steps, legacy["QC_STEPS_FIELDS"])
    for bucket, mask in canonical_review_masks.items():
        _write_review_table(review_table_paths[bucket], canonical_harmonized.loc[mask].copy(), output_fields)
    for bucket, mask in derived_review_masks.items():
        _write_review_table(review_table_paths[bucket], derived_harmonized.loc[mask].copy(), output_fields)
    metrics.write_json(artifacts["qc_metrics_json"])
    stage_timings["output_writing_seconds"] = _elapsed_seconds(stage_started)
    total_runtime_seconds = _elapsed_seconds(total_started)

    review_table_summary = {}
    for bucket, path in review_table_paths.items():
        if bucket in canonical_review_masks:
            count = int(canonical_review_masks[bucket].sum())
            output_build = "GRCh37"
        else:
            count = int(derived_review_masks[bucket].sum())
            output_build = "GRCh38"
        review_table_summary[bucket] = {
            "row_count": count,
            "path": str(path),
            "output_build": output_build,
        }

    effect_semantics = _effect_semantics_summary(resolved_mapping, harmonization.summary)
    frequency_semantics = _frequency_semantics_summary(resolved_mapping)
    row_accounting = {
        "input_rows": int(len(input_frame)),
        "canonical_harmonized_rows": int(len(canonical_harmonized)),
        "canonical_filtered_rows": int(len(canonical_filtered)),
        "derived_harmonized_rows": int(len(derived_harmonized)),
        "derived_filtered_rows": int(len(derived_filtered)),
        "derived_unmapped_rows": liftover_unmapped_count,
    }
    report_contract = {
        "status": "defined_pre_reporting_v1",
        "run_metadata_fields": [
            "run_id",
            "started_at_utc",
            "implementation_boundary",
            "configs",
            "references",
            "tools",
        ],
        "study_context_fields": [
            "phenotype_name",
            "study_type",
            "ancestry_label",
            "n_study",
        ],
        "source_build_fields": [
            "source_build_declared",
            "source_build_assumption_for_reference_check",
        ],
        "row_accounting": row_accounting,
        "required_summaries": [
            "missingness_summary_for_key_fields",
            "numeric_sanity_summary",
            "dbsnp_summary_counts",
            "duplicate_summary",
            "multiallelic_summary",
            "strand_ambiguity_summary",
            "derived_unmapped_summary",
            "effect_semantics_statement",
            "frequency_semantics_statement",
            "top_hit_snapshot",
        ],
        "review_buckets": _review_bucket_definitions(),
        "review_tables": review_table_summary,
        "future_report_plots": [
            "qq_plot",
            "lambda_gc",
            "manhattan_plot",
            "effect_size_distribution",
            "frequency_distribution",
        ],
    }

    metadata = {
        "run_id": metrics.run_id,
        "started_at_utc": started_at,
        "skill_name": "GWAS Harmonization",
        "implementation_boundary": "canonical_grch37_plus_derived_grch38_local_v1",
        "governing_build_resolution": {
            "approved_input_build": args.approved_input_build,
            "build_resolution_sha256": args.build_resolution_sha256,
            "integration_gate_applied": args.approved_input_build is not None,
        },
        "runtime": {
            "total_runtime_seconds": total_runtime_seconds,
            "stage_timings_seconds": stage_timings,
        },
        "runtime_environment": _harmonization_runtime_environment(),
        "input": {
            "path": str(Path(args.input).resolve()),
            "row_count": int(len(input_frame)),
            "size_bytes": input_size_bytes,
            "sha256": _sha256_file(args.input),
        },
        "configs": {
            "mapping": str(Path(args.mapping).resolve()),
            "study_config": str(Path(args.study_config).resolve()),
            "qc_profile": str(Path(args.qc_profile).resolve()),
            "reference_bundle": str(Path(args.reference_bundle).resolve()),
        },
        "config_sha256": {
            "mapping": _sha256_file(args.mapping),
            "study_config": _sha256_file(args.study_config),
            "qc_profile": _sha256_file(args.qc_profile),
            "reference_bundle": _sha256_file(args.reference_bundle),
        },
        "study_context": {
            "phenotype_name": str(study_cfg.get("phenotype_name", "unknown")),
            "study_type": str(study_cfg.get("study_type", "unknown")),
            "ancestry_label": str(study_cfg.get("ancestry_label", "unknown")),
            "n_study": study_cfg.get("n_study"),
            "notes": study_cfg.get("notes", []),
        },
        "report_ready_semantics": {
            "report_chr_supported_values": ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "20", "21", "22", "X", "Y", "MT"],
            "chromosome_normalization_rule": "Strip optional chr prefix, uppercase sex chromosomes, and normalize M to MT for report-facing fields.",
            "effect": effect_semantics,
            "frequency": frequency_semantics,
        },
        "builds": {
            "source_build_declared": source_build_declared,
            "source_build_assumption_for_reference_check": source_build_assumption,
            "canonical_grch37": {
                "build": "GRCh37",
                "reference_check_tool": "GWASLab.check_ref",
                "reference_check_ref_seq": grch37_fasta,
                "status_after_ref": sorted(set(canonical_harmonized["gwaslab_status_after_ref"])),
                "harmonized_row_count": int(len(canonical_harmonized)),
                "filtered_row_count": int(len(canonical_filtered)),
            },
            "derived_grch38": {
                "build": "GRCh38",
                "derivation_method": "GWASLab.liftover",
                "derivation_chain": grch37_to_grch38_chain,
                "status_after_liftover": _status_values(derived_harmonized["gwaslab_status_after_liftover"]),
                "harmonized_row_count": int(len(derived_harmonized)),
                "filtered_row_count": int(len(derived_filtered)),
                "unmapped_row_count": liftover_unmapped_count,
            },
        },
        "references": {
            "grch37_fasta": grch37_fasta,
            "grch37_dbsnp": grch37_dbsnp,
            "grch37_to_grch38_chain": grch37_to_grch38_chain,
        },
        "reference_identities": {
            "grch37_fasta": {
                "source": bundle["grch37"]["fasta"].get("source"),
                "version": bundle["grch37"]["fasta"].get("version"),
                "sha256": bundle["grch37"]["fasta"].get("sha256"),
            },
            "grch37_dbsnp": {
                "source": bundle["grch37"]["dbsnp"].get("source"),
                "version": bundle["grch37"]["dbsnp"].get("version"),
                "sha256": bundle["grch37"]["dbsnp"].get("sha256"),
            },
            "grch37_to_grch38_chain": {
                "source": bundle["chains"]["grch37_to_grch38"].get("source"),
                "version": bundle["chains"]["grch37_to_grch38"].get("version"),
                "sha256": bundle["chains"]["grch37_to_grch38"].get("sha256"),
            },
            "checksum_note": "Null here means the bundle did not supply a checksum; the integration adapter independently requires and verifies its checksum registry.",
        },
        "tools": {
            "reference_check_tool": "GWASLab.check_ref",
            "dbsnp_annotation_tool": "GWASLab.assign_rsid",
            "liftover_tool": "GWASLab.liftover",
        },
        "summaries": {
            "local_normalization": harmonization.summary,
            "scientific_correction": {
                "row_identity": "source_row_id",
                "classification_operation": "GWASLab.check_ref",
                "correction_operation": "GWASLab.flip_allele_stats",
                "transformation_counts": legacy["transformation_counts"](canonical_harmonized).to_dict(),
            },
            "dbsnp_annotation": dbsnp_summary,
            "qc": qc_result.summary,
            "duplicate_review": {
                "exact_duplicate_variant_count": int(canonical_review_masks["duplicate_variant"].sum()),
                "exact_duplicate_variant_detection_rule": "Duplicate report_variant_key values: report_chr:pos:effect_allele:other_allele",
            },
            "multiallelic_style_review": {
                "multiallelic_style_count": int(canonical_review_masks["multiallelic_style"].sum()),
                "multiallelic_style_detection_rule": "Rows flagged qc_non_biallelic or loci with >1 distinct allele pair at the same report_locus_key",
                "multiallelic_locus_count": int(qc_result.summary.get("multiallelic_locus_count", 0)),
            },
            "strand_ambiguity_review": {
                "strand_ambiguous_count": int(canonical_review_masks["strand_ambiguous"].sum()),
                "strand_ambiguity_detection_rule": "A/T, T/A, C/G, or G/C allele pairs are flagged as strand ambiguous",
                "filtered_output_policy": "retain_if_otherwise_valid",
            },
            "row_accounting": row_accounting,
            "gwaslab_status_initial": sorted(set(work["gwaslab_status_initial"])),
            "gwaslab_status_after_basic": sorted(set(work["gwaslab_status_after_basic"])),
            "gwaslab_status_after_ref": sorted(set(work["gwaslab_status_after_ref"])),
            "gwaslab_status_after_liftover": _status_values(derived_harmonized["gwaslab_status_after_liftover"]),
            "top_hits_snapshot": _top_hits_snapshot(canonical_filtered),
        },
        "report_contract": report_contract,
        "outputs": {
            "canonical_grch37": {
                "harmonized_tsv_gz": str(artifacts["canonical_harmonized_tsv_gz"]),
                "filtered_tsv_gz": str(artifacts["canonical_filtered_tsv_gz"]),
            },
            "derived_grch38": {
                "harmonized_tsv_gz": str(artifacts["derived_harmonized_tsv_gz"]),
                "filtered_tsv_gz": str(artifacts["derived_filtered_tsv_gz"]),
            },
            "shared": {
                "qc_metrics_json": str(artifacts["qc_metrics_json"]),
                "qc_steps_tsv": str(artifacts["qc_steps_tsv"]),
                "run_log": str(artifacts["run_log"]),
                "metadata_yaml": str(artifacts["metadata_yaml"]),
                "review_tables": review_table_summary,
            },
        },
        "output_sha256": {
            "canonical_harmonized_tsv_gz": _sha256_file(artifacts["canonical_harmonized_tsv_gz"]),
            "canonical_filtered_tsv_gz": _sha256_file(artifacts["canonical_filtered_tsv_gz"]),
            "derived_harmonized_tsv_gz": _sha256_file(artifacts["derived_harmonized_tsv_gz"]),
            "derived_filtered_tsv_gz": _sha256_file(artifacts["derived_filtered_tsv_gz"]),
            "qc_metrics_json": _sha256_file(artifacts["qc_metrics_json"]),
            "qc_steps_tsv": _sha256_file(artifacts["qc_steps_tsv"]),
        },
        "notes": [
            "This implementation slice covers canonical GRCh37 output and derived GRCh38 output in the local-first validation path.",
            "GRCh38 is derived only from the canonical GRCh37 result.",
            "When source build remains declared as unknown, the run records an explicit GRCh37 assumption for the reference-check step.",
            "This slice exercises GRCh37 dbSNP-backed rsID confirmation and annotation without overwriting the original snp_id field.",
            "Review tables and report-ready metadata are emitted to support a later reporting layer without changing the core harmonization path.",
        ],
    }
    with artifacts["metadata_yaml"].open("w", encoding="utf-8") as handle:
        yaml.safe_dump(metadata, handle, sort_keys=False)

    logger.info("Resolved mapping: %s", json.dumps(resolved_mapping.columns, sort_keys=True))
    logger.info("Stage timings (seconds): %s", json.dumps(stage_timings, sort_keys=True))
    logger.info("Total runtime (seconds): %s", total_runtime_seconds)
    logger.info("Local normalization summary: %s", json.dumps(harmonization.summary, sort_keys=True))
    logger.info("dbSNP annotation summary: %s", json.dumps(dbsnp_summary, sort_keys=True))
    logger.info("GWASLab status after ref: %s", ", ".join(sorted(set(work["gwaslab_status_after_ref"]))))
    logger.info("GWASLab status after liftover: %s", ", ".join(_status_values(derived_harmonized["gwaslab_status_after_liftover"])))
    logger.info("QC summary: %s", json.dumps(qc_result.summary, sort_keys=True))
    logger.info("Review table summary: %s", json.dumps(review_table_summary, sort_keys=True))
    logger.info("Canonical harmonized output: %s", artifacts["canonical_harmonized_tsv_gz"])
    logger.info("Canonical filtered output: %s", artifacts["canonical_filtered_tsv_gz"])
    logger.info("Derived harmonized output: %s", artifacts["derived_harmonized_tsv_gz"])
    logger.info("Derived filtered output: %s", artifacts["derived_filtered_tsv_gz"])
    logger.info("QC steps: %s", artifacts["qc_steps_tsv"])
    logger.info("QC metrics: %s", artifacts["qc_metrics_json"])
    logger.info("Metadata YAML: %s", artifacts["metadata_yaml"])
    logger.info("Canonical GRCh37 plus derived GRCh38 implementation run completed")

    print(f"Canonical harmonized output: {artifacts['canonical_harmonized_tsv_gz']}")
    print(f"Canonical filtered output: {artifacts['canonical_filtered_tsv_gz']}")
    print(f"Derived harmonized output: {artifacts['derived_harmonized_tsv_gz']}")
    print(f"Derived filtered output: {artifacts['derived_filtered_tsv_gz']}")
    print(f"QC steps: {artifacts['qc_steps_tsv']}")
    print(f"QC metrics: {artifacts['qc_metrics_json']}")
    print(f"Metadata: {artifacts['metadata_yaml']}")
    print(f"Log: {artifacts['run_log']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
