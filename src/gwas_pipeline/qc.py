from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


QC_STEPS_FIELDS = [
    "step_order",
    "step",
    "action",
    "rows_considered",
    "rows_flagged",
    "rows_excluded",
    "rows_remaining",
    "policy",
]

_VALID_BASES = {"A", "C", "G", "T"}
_VALID_CHROMS = {str(chrom) for chrom in range(1, 23)} | {"X", "Y", "MT", "M"}
_STRAND_AMBIGUOUS = {"AT", "TA", "CG", "GC"}
# DL-005: insertion/deletion coded as I/D (e.g. Howard et al. 2019) cannot be checked against
# the reference sequence; they get their own exclusion reason instead of a reference mismatch.
_INDEL_ID_CODES = {"I", "D"}


@dataclass(slots=True)
class QCResult:
    harmonized_frame: pd.DataFrame
    filtered_frame: pd.DataFrame
    qc_steps: pd.DataFrame
    summary: dict[str, object]


def _clean_text(series: pd.Series) -> pd.Series:
    text = series.astype("string").str.strip()
    return text.replace({"": pd.NA, "NA": pd.NA, "N/A": pd.NA, "NULL": pd.NA, "NONE": pd.NA, ".": pd.NA})


def _to_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(_clean_text(series), errors="coerce")


def _bool_text(series: pd.Series) -> pd.Series:
    return series.map(lambda value: "true" if bool(value) else "false")


def apply_qc(harmonized_frame: pd.DataFrame, qc_cfg: dict) -> QCResult:
    frame = harmonized_frame.copy()
    total_rows = len(frame)

    required_fields = [str(field) for field in qc_cfg.get("required_fields", [])]
    thresholds = qc_cfg.get("thresholds", {}) or {}

    clean_columns = {column: _clean_text(frame[column]) for column in frame.columns}
    numeric_columns = {
        "pos": _to_numeric(frame["pos"]),
        "pvalue": _to_numeric(frame["pvalue"]),
        "beta": _to_numeric(frame["beta"]),
        "odds_ratio": _to_numeric(frame["odds_ratio"]),
        "se": _to_numeric(frame["se"]),
        "effect_allele_frequency": _to_numeric(frame["effect_allele_frequency"]),
        "n_snp": _to_numeric(frame["n_snp"]),
    }

    missing_core = pd.Series(False, index=frame.index)
    for field in required_fields:
        missing_core = missing_core | clean_columns[field].isna()

    chr_series = clean_columns["chr"].str.upper()
    pos_series = numeric_columns["pos"]
    invalid_chr_pos = chr_series.isna() | ~chr_series.isin(_VALID_CHROMS) | pos_series.isna() | (pos_series < 1)
    if "original_position" in frame.columns:
        source_position = _to_numeric(frame["original_position"])
        non_integer_position = source_position.notna() & (source_position != source_position.round())
    else:
        non_integer_position = pd.Series(False, index=frame.index)

    effect_allele = clean_columns["effect_allele"].str.upper()
    other_allele = clean_columns["other_allele"].str.upper()
    effect_len = effect_allele.str.len()
    other_len = other_allele.str.len()
    non_biallelic = (
        effect_allele.notna()
        & other_allele.notna()
        & ((effect_len != 1) | (other_len != 1))
    )
    indel_id_coding = (
        effect_allele.isin(_INDEL_ID_CODES) & other_allele.isin(_INDEL_ID_CODES) & (effect_allele != other_allele)
    ).fillna(False)
    invalid_alleles = (
        effect_allele.isna()
        | other_allele.isna()
        | ~effect_allele.isin(_VALID_BASES)
        | ~other_allele.isin(_VALID_BASES)
        | (effect_allele == other_allele)
    ) & ~indel_id_coding
    strand_ambiguous = (
        effect_allele.isin(_VALID_BASES)
        & other_allele.isin(_VALID_BASES)
        & (effect_allele.fillna("") + other_allele.fillna("")).isin(_STRAND_AMBIGUOUS)
    )

    pvalue = numeric_columns["pvalue"]
    pvalue_min = thresholds.get("pvalue_min_exclusive")
    pvalue_max = thresholds.get("pvalue_max_inclusive")
    invalid_pvalue = pvalue.isna()
    if pvalue_min is not None:
        invalid_pvalue = invalid_pvalue | (pvalue <= float(pvalue_min))
    if pvalue_max is not None:
        invalid_pvalue = invalid_pvalue | (pvalue > float(pvalue_max))

    beta = numeric_columns["beta"]
    odds_ratio = numeric_columns["odds_ratio"]
    invalid_effect = beta.isna() & odds_ratio.isna()

    se = numeric_columns["se"]
    missing_se = clean_columns["se"].isna()
    invalid_se = (~missing_se) & (se.isna() | (se <= 0))

    eaf = numeric_columns["effect_allele_frequency"]
    eaf_min = thresholds.get("effect_allele_frequency_min")
    eaf_max = thresholds.get("effect_allele_frequency_max")
    eaf_out_of_bounds = pd.Series(False, index=frame.index)
    if eaf_min is not None:
        eaf_out_of_bounds = eaf_out_of_bounds | (eaf.notna() & (eaf < float(eaf_min)))
    if eaf_max is not None:
        eaf_out_of_bounds = eaf_out_of_bounds | (eaf.notna() & (eaf > float(eaf_max)))

    n_snp = numeric_columns["n_snp"]
    min_n_snp = thresholds.get("min_n_snp")
    below_min_n_snp = pd.Series(False, index=frame.index)
    if min_n_snp is not None:
        below_min_n_snp = n_snp.notna() & (n_snp < float(min_n_snp))

    # Per-variant sample size (harmonize.sample_size_source): missing or invalid counts fail closed.
    if "sample_size_source" in frame.columns:
        sample_size_source = clean_columns["sample_size_source"]
        missing_sample_size = (sample_size_source == "per_variant_missing").fillna(False)
        invalid_sample_size = (sample_size_source == "per_variant_invalid").fillna(False)
    else:
        missing_sample_size = invalid_sample_size = pd.Series(False, index=frame.index)

    variant_key = (
        chr_series.fillna("")
        + ":"
        + clean_columns["pos"].fillna("")
        + ":"
        + effect_allele.fillna("")
        + ":"
        + other_allele.fillna("")
    )
    valid_variant_key = ~(chr_series.isna() | clean_columns["pos"].isna() | effect_allele.isna() | other_allele.isna())
    duplicate_variant = valid_variant_key & variant_key.duplicated(keep=False)
    duplicate_variant_drop = valid_variant_key & variant_key.duplicated(keep="first")

    frame["qc_missing_core"] = _bool_text(missing_core)
    frame["qc_invalid_chr_pos"] = _bool_text(invalid_chr_pos)
    frame["qc_invalid_alleles"] = _bool_text(invalid_alleles)
    frame["qc_non_biallelic"] = _bool_text(non_biallelic)
    frame["qc_invalid_pvalue"] = _bool_text(invalid_pvalue)
    frame["qc_invalid_effect"] = _bool_text(invalid_effect)
    frame["qc_missing_se"] = _bool_text(missing_se)
    frame["qc_invalid_se"] = _bool_text(invalid_se)
    frame["qc_duplicate_variant"] = _bool_text(duplicate_variant)
    frame["qc_strand_ambiguous"] = _bool_text(strand_ambiguous)
    frame["qc_effect_allele_frequency_out_of_bounds"] = _bool_text(eaf_out_of_bounds)
    frame["qc_below_min_n_snp"] = _bool_text(below_min_n_snp)

    fail_reason_masks = [
        ("missing_core_fields", missing_core),
        ("invalid_chr_or_pos", invalid_chr_pos),
        ("non_integer_position", non_integer_position),
        ("indel_id_coding", indel_id_coding),
        ("invalid_or_missing_alleles", invalid_alleles),
        ("non_biallelic_snp", non_biallelic),
        ("invalid_pvalue", invalid_pvalue),
        ("invalid_effect_representation", invalid_effect),
        ("missing_se", missing_se),
        ("invalid_se", invalid_se),
        ("effect_allele_frequency_out_of_bounds", eaf_out_of_bounds),
        ("n_snp_below_threshold", below_min_n_snp),
        ("missing_sample_size", missing_sample_size),
        ("invalid_sample_size", invalid_sample_size),
    ]

    dropped_reasons: list[str] = []
    for idx in frame.index:
        reasons = [label for label, mask in fail_reason_masks if bool(mask.loc[idx])]
        if bool(duplicate_variant_drop.loc[idx]):
            reasons.append("duplicate_variant_key")
        dropped_reasons.append(";".join(reasons) if reasons else "NA")

    keep_mask = pd.Series(True, index=frame.index)
    step_rows: list[dict[str, object]] = []

    ordered_steps = [
        ("missing_core_fields", "drop_filtered_output", missing_core, "Required fields from qc profile must be present."),
        ("invalid_chr_or_pos", "drop_filtered_output", invalid_chr_pos, "Chromosome must be standard and position must be >= 1."),
        ("non_integer_position", "drop_filtered_output", non_integer_position, "Source positions must be integers; they are never rounded."),
        ("indel_id_coding", "drop_filtered_output", indel_id_coding, "I/D-coded indels cannot be reference-checked (DL-005)."),
        ("invalid_or_missing_alleles", "drop_filtered_output", invalid_alleles, "Alleles must be present, distinct, and among A/C/G/T."),
        ("non_biallelic_snp", "drop_filtered_output", non_biallelic, "Only single-base biallelic SNPs are retained in the filtered output."),
        ("invalid_pvalue", "drop_filtered_output", invalid_pvalue, "P-values must satisfy configured bounds."),
        ("invalid_effect_representation", "drop_filtered_output", invalid_effect, "A usable beta/effect estimate must be available."),
        ("missing_se", "drop_filtered_output", missing_se, "Rows with missing standard error fail the default filtered output."),
        ("invalid_se", "drop_filtered_output", invalid_se, "Standard error must be numeric and > 0."),
        ("effect_allele_frequency_out_of_bounds", "drop_filtered_output", eaf_out_of_bounds, "Apply only when effect_allele_frequency is available."),
        ("n_snp_below_threshold", "drop_filtered_output", below_min_n_snp, "Apply only when n_snp is available."),
        ("missing_sample_size", "drop_filtered_output", missing_sample_size,
         "Per-variant n_cases/n_controls are mapped but missing for this row; the study-level value is not substituted."),
        ("invalid_sample_size", "drop_filtered_output", invalid_sample_size,
         "Per-variant n_cases/n_controls must be positive integers; values are never rounded."),
        (
            "duplicate_variant_key",
            "drop_filtered_output",
            duplicate_variant_drop,
            str((qc_cfg.get("policies", {}) or {}).get("duplicate_variant_key", "drop_filtered_output")),
        ),
        (
            "strand_ambiguous",
            str((qc_cfg.get("policies", {}) or {}).get("strand_ambiguous", "flag")),
            strand_ambiguous,
            "Rows are retained by default but flagged as strand ambiguous.",
        ),
    ]

    for step_order, (step_name, action, mask, policy) in enumerate(ordered_steps, start=1):
        considered = int(keep_mask.sum()) if action != "flag" else total_rows
        if action == "flag":
            flagged = int(mask.sum())
            excluded = 0
            remaining = int(keep_mask.sum())
        else:
            newly_excluded = keep_mask & mask
            flagged = int(mask.sum())
            excluded = int(newly_excluded.sum())
            keep_mask = keep_mask & ~mask
            remaining = int(keep_mask.sum())
        step_rows.append(
            {
                "step_order": step_order,
                "step": step_name,
                "action": action,
                "rows_considered": considered,
                "rows_flagged": flagged,
                "rows_excluded": excluded,
                "rows_remaining": remaining,
                "policy": policy,
            }
        )

    frame["qc_passes_filter"] = _bool_text(keep_mask)
    frame["qc_dropped_reason"] = pd.Series(dropped_reasons, index=frame.index, dtype="string")

    any_flag = (
        missing_core
        | invalid_chr_pos
        | non_integer_position
        | invalid_alleles
        | indel_id_coding
        | non_biallelic
        | invalid_pvalue
        | invalid_effect
        | missing_se
        | invalid_se
        | duplicate_variant
        | strand_ambiguous
        | eaf_out_of_bounds
        | below_min_n_snp
        | missing_sample_size
        | invalid_sample_size
    )
    frame["qc_status"] = pd.Series("pass", index=frame.index, dtype="string")
    frame.loc[keep_mask & any_flag, "qc_status"] = "flagged"
    frame.loc[~keep_mask, "qc_status"] = "failed_filtered"

    filtered_frame = frame.loc[keep_mask].copy()
    qc_steps = pd.DataFrame(step_rows, columns=QC_STEPS_FIELDS)
    summary = {
        "qc_total_rows": total_rows,
        "qc_passed_rows": int(keep_mask.sum()),
        "qc_excluded_rows": int((~keep_mask).sum()),
        "qc_flagged_rows": int((keep_mask & any_flag).sum()),
        "missing_core_count": int(missing_core.sum()),
        "invalid_chr_pos_count": int(invalid_chr_pos.sum()),
        "non_integer_position_count": int(non_integer_position.sum()),
        "invalid_alleles_count": int(invalid_alleles.sum()),
        "indel_id_coding_count": int(indel_id_coding.sum()),
        "non_biallelic_count": int(non_biallelic.sum()),
        "invalid_pvalue_count": int(invalid_pvalue.sum()),
        "invalid_effect_count": int(invalid_effect.sum()),
        "missing_se_count": int(missing_se.sum()),
        "invalid_se_count": int(invalid_se.sum()),
        "duplicate_variant_count": int(duplicate_variant.sum()),
        "strand_ambiguous_count": int(strand_ambiguous.sum()),
        "effect_allele_frequency_out_of_bounds_count": int(eaf_out_of_bounds.sum()),
        "below_min_n_snp_count": int(below_min_n_snp.sum()),
    }
    return QCResult(
        harmonized_frame=frame,
        filtered_frame=filtered_frame,
        qc_steps=qc_steps,
        summary=summary,
    )


PALINDROMIC_REASON = "palindromic_ambiguous"
DEFAULT_MAX_EXCLUDED_FRACTION = 0.05


def evaluate_drop_gate(frame: pd.DataFrame, *, max_excluded_fraction: float = DEFAULT_MAX_EXCLUDED_FRACTION) -> dict[str, object]:
    """Excluded-variant gate (DL-003).

    A row counts as excluded when it fails the filtered output for any reason other than
    palindromic quarantine, which is reported separately. Review is required when the excluded
    fraction of all input rows is strictly greater than ``max_excluded_fraction``.
    """
    total = int(len(frame))
    failed = frame["qc_passes_filter"].astype(str).str.lower() != "true"
    by_reason: dict[str, int] = {}
    excluded = palindromic = 0
    for is_failed, raw in zip(failed, frame["qc_dropped_reason"].astype(str)):
        if not is_failed:
            continue
        reasons = [reason for reason in raw.split(";") if reason and reason != "NA"]
        if PALINDROMIC_REASON in reasons:
            palindromic += 1
        other = [reason for reason in reasons if reason != PALINDROMIC_REASON]
        if not reasons:
            other = ["unspecified"]
        if not other:
            continue
        excluded += 1
        for reason in other:
            by_reason[reason] = by_reason.get(reason, 0) + 1
    fraction = excluded / total if total else 0.0
    requires_review = fraction > max_excluded_fraction
    return {
        "schema_version": "drop_gate.v1",
        "total_rows": total,
        "excluded_rows": excluded,
        "excluded_fraction": fraction,
        "max_excluded_fraction": max_excluded_fraction,
        "requires_review": requires_review,
        "reason": "excluded_fraction_above_threshold" if requires_review else None,
        "excluded_by_reason": dict(sorted(by_reason.items(), key=lambda item: (-item[1], item[0]))),
        "palindromic_quarantined_rows": palindromic,
    }


DEFAULT_MAX_SNV_REFERENCE_MISMATCH_FRACTION = 0.01


def evaluate_reference_mismatch_gate(
    frame: pd.DataFrame, *, max_fraction: float = DEFAULT_MAX_SNV_REFERENCE_MISMATCH_FRACTION
) -> dict[str, object]:
    """DL-005: SNV reference mismatches (I/D-coded indels not counted) above ``max_fraction`` of
    input rows suggest a build or strand problem and require review (strictly greater)."""
    total = int(len(frame))
    status = frame["reference_alignment_status"].astype(str)
    mismatches = int((status == "REFERENCE_MISMATCH").sum())
    fraction = mismatches / total if total else 0.0
    requires_review = fraction > max_fraction
    return {
        "schema_version": "reference_mismatch_gate.v1",
        "total_rows": total,
        "snv_reference_mismatch_rows": mismatches,
        "snv_reference_mismatch_fraction": fraction,
        "max_fraction": max_fraction,
        "indel_id_coding_rows": int((status == "INDEL_ID_CODING").sum()),
        "requires_review": requires_review,
        "reason": "snv_reference_mismatch_fraction_above_threshold" if requires_review else None,
    }
