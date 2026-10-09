from __future__ import annotations

import math
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import pandas as pd


HARMONIZED_FIELDS = [
    "source_row_id",
    "original_identifier",
    "snp_id",
    "canonical_rsid",
    "identifier_source",
    "rsid_backfilled",
    "chr",
    "pos",
    "original_position",
    "effect_allele",
    "other_allele",
    "reference_allele",
    "alternate_allele",
    "effect_allele_frequency",
    "pvalue",
    "beta",
    "odds_ratio",
    "se",
    "ci_lower",
    "ci_upper",
    "zscore",
    "n_snp",
    "n_study",
    "n_cases",
    "n_controls",
    "neff",
    "total_n",
    "sample_size_source",
    "study_type",
    "phenotype_name",
    "genome_build",
    "source_file",
    "harmonization_status",
    "qc_missing_core",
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
    "qc_passes_filter",
    "qc_dropped_reason",
    "qc_status",
]

_FLOAT_RE = re.compile(r"[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?")


class PValueScaleError(ValueError):
    """P-values contradict the declared scale; the run must stop for human review (audit C3)."""

    def __init__(
        self,
        *,
        code: str,
        column: str,
        pvalue_scale: str,
        offending: pd.Series,
        source_row_ids: pd.Series,
        min_fraction: float,
        min_count: int,
    ) -> None:
        self.code = code
        self.threshold = {"min_fraction": min_fraction, "min_count": min_count}
        self.column = column
        self.pvalue_scale = pvalue_scale
        self.offending_count = int(len(offending))
        self.examples = [
            {"source_row_id": str(source_row_ids.loc[idx]), "value": float(value)}
            for idx, value in offending.head(10).items()
        ]
        super().__init__(
            f"{code}: {self.offending_count} value(s) in column {column!r} contradict pvalue_scale={pvalue_scale!r}; "
            "verify the column's scale and declare it explicitly. No rows were dropped."
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": "harmonisation_escalation.v1",
            "code": self.code,
            "message": str(self),
            "column": self.column,
            "pvalue_scale": self.pvalue_scale,
            "offending_count": self.offending_count,
            "threshold": dict(self.threshold),
            "examples": self.examples,
            "requires_human_review": True,
        }


# DL-002: a column-level scale contradiction escalates the run; isolated invalid values are
# excluded row by row (reason invalid_pvalue). Overridable from the QC profile thresholds.
DEFAULT_SCALE_CONTRADICTION_MIN_FRACTION = 0.001
DEFAULT_SCALE_CONTRADICTION_MIN_COUNT = 5


@dataclass(slots=True)
class HarmonizationResult:
    frame: pd.DataFrame
    summary: dict[str, object]


def _clean_scalar(value) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    if text == "" or text.upper() in {"NA", "N/A", "NULL", "NONE", "."}:
        return None
    return text


def _clean_text_series(series: pd.Series) -> pd.Series:
    text = series.astype("string").str.strip()
    text = text.replace({"": pd.NA, "NA": pd.NA, "N/A": pd.NA, "NULL": pd.NA, "NONE": pd.NA, ".": pd.NA})
    return text


def _safe_numeric_series(series: pd.Series) -> pd.Series:
    return pd.to_numeric(_clean_text_series(series), errors="coerce")


def _stringify_series(series: pd.Series) -> pd.Series:
    def convert(value):
        if value is None or pd.isna(value):
            return "NA"
        if isinstance(value, float):
            if math.isnan(value) or math.isinf(value):
                return "NA"
            return f"{value:.12g}"
        return str(value)

    return series.map(convert)


def _chrom_series(series: pd.Series) -> pd.Series:
    return _clean_text_series(series).str.replace(r"^chr", "", regex=True, case=False)


def _parse_ci_pair(value) -> tuple[float | None, float | None]:
    cleaned = _clean_scalar(value)
    if cleaned is None:
        return (None, None)
    numbers = _FLOAT_RE.findall(cleaned)
    if len(numbers) < 2:
        return (None, None)
    try:
        return (float(numbers[0]), float(numbers[1]))
    except ValueError:
        return (None, None)


def _compute_se_from_ci(effect_is_or: bool, ci_lower: float | None, ci_upper: float | None) -> float | None:
    if ci_lower is None or ci_upper is None:
        return None
    if effect_is_or and (ci_lower <= 0 or ci_upper <= 0):
        return None
    denom = 2.0 * 1.96
    if effect_is_or:
        return (math.log(ci_upper) - math.log(ci_lower)) / denom
    return (ci_upper - ci_lower) / denom


def _compute_neff(n_cases: int | None, n_controls: int | None) -> float | None:
    if n_cases in (None, 0) or n_controls in (None, 0):
        return None
    return 4.0 / ((1.0 / n_cases) + (1.0 / n_controls))


# Per-row sample-size provenance (column sample_size_source).
SAMPLE_SIZE_PER_VARIANT = "per_variant"
SAMPLE_SIZE_PER_VARIANT_MISSING = "per_variant_missing"
SAMPLE_SIZE_PER_VARIANT_INVALID = "per_variant_invalid"
SAMPLE_SIZE_STUDY_LEVEL = "study_level_fallback"


def _sample_size(value) -> tuple[int | None, str]:
    """Parse one per-variant count: a positive integer (an integral decimal such as '248747.0' is the same value).

    Returns (count, status); a missing value is per_variant_missing and anything else that is not a positive
    integer is per_variant_invalid. Values are never rounded or coerced.
    """
    text = _clean_scalar(value)
    if text is None:
        return None, SAMPLE_SIZE_PER_VARIANT_MISSING
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None, SAMPLE_SIZE_PER_VARIANT_INVALID
    if not number.is_finite() or number != number.to_integral_value() or number <= 0:
        return None, SAMPLE_SIZE_PER_VARIANT_INVALID
    if not math.isfinite(float(number)):  # not representable for neff; a representation limit, not a threshold
        return None, SAMPLE_SIZE_PER_VARIANT_INVALID
    return int(number), SAMPLE_SIZE_PER_VARIANT


def _mapped(frame: pd.DataFrame, mapping: dict[str, str | None], field: str) -> pd.Series:
    column = mapping.get(field)
    if column is None:
        return pd.Series(pd.NA, index=frame.index, dtype="object")
    return frame[column]


def harmonize_rows(
    frame: pd.DataFrame,
    mapping: dict[str, str | None],
    study_cfg: dict,
    source_file: str,
    *,
    pvalue_scale: str,
    scale_contradiction_min_fraction: float = DEFAULT_SCALE_CONTRADICTION_MIN_FRACTION,
    scale_contradiction_min_count: int = DEFAULT_SCALE_CONTRADICTION_MIN_COUNT,
) -> HarmonizationResult:
    study_type = str(study_cfg["study_type"])
    phenotype_name = str(study_cfg["phenotype_name"])
    genome_build = str(study_cfg["genome_build"])
    n_study = int(study_cfg["n_study"]) if study_cfg.get("n_study") is not None else None
    per_variant_n = mapping.get("n_cases") is not None and mapping.get("n_controls") is not None
    if per_variant_n:
        # Per-variant counts from the input; study-level values are not used for any row.
        parsed_cases = [_sample_size(value) for value in _mapped(frame, mapping, "n_cases")]
        parsed_controls = [_sample_size(value) for value in _mapped(frame, mapping, "n_controls")]
        n_cases = [count for count, _ in parsed_cases]
        n_controls = [count for count, _ in parsed_controls]
        statuses = []
        for (_, case_status), (_, control_status) in zip(parsed_cases, parsed_controls):
            if SAMPLE_SIZE_PER_VARIANT_INVALID in (case_status, control_status):
                statuses.append(SAMPLE_SIZE_PER_VARIANT_INVALID)
            elif SAMPLE_SIZE_PER_VARIANT_MISSING in (case_status, control_status):
                statuses.append(SAMPLE_SIZE_PER_VARIANT_MISSING)
            else:
                statuses.append(SAMPLE_SIZE_PER_VARIANT)
        valid = [status == SAMPLE_SIZE_PER_VARIANT for status in statuses]
        n_cases = [count if ok else None for count, ok in zip(n_cases, valid)]
        n_controls = [count if ok else None for count, ok in zip(n_controls, valid)]
        total_n = [(a + b) if ok else None for a, b, ok in zip(n_cases, n_controls, valid)]
        neff = [_compute_neff(a, b) if ok else None for a, b, ok in zip(n_cases, n_controls, valid)]
        sample_size_source = statuses
    else:
        n_cases = int(study_cfg["n_cases"]) if study_cfg.get("n_cases") is not None else None
        n_controls = int(study_cfg["n_controls"]) if study_cfg.get("n_controls") is not None else None
        total_n = (n_cases + n_controls) if (n_cases is not None and n_controls is not None) else None
        neff = _compute_neff(n_cases, n_controls)
        sample_size_source = SAMPLE_SIZE_STUDY_LEVEL

    out = pd.DataFrame(index=frame.index)
    # This identifier is deliberately independent of coordinates, alleles, and
    # variant identifiers because all of those may change during harmonisation.
    out["source_row_id"] = [f"row-{position:012d}" for position in range(1, len(frame) + 1)]
    out["original_identifier"] = _clean_text_series(_mapped(frame, mapping, "snp_id"))
    out["snp_id"] = out["original_identifier"]
    input_is_rsid = out["original_identifier"].str.fullmatch(r"rs\d+", case=False, na=False)
    out["canonical_rsid"] = out["original_identifier"].where(input_is_rsid)
    out["identifier_source"] = pd.Series("NA", index=frame.index, dtype="string")
    out.loc[input_is_rsid, "identifier_source"] = "input_unverified"
    out["rsid_backfilled"] = "false"
    out["chr"] = _chrom_series(_mapped(frame, mapping, "chr"))
    # Positions are never rounded (audit M9): a non-integer value becomes missing, keeps its
    # source text in original_position, and QC excludes it as non_integer_position.
    out["original_position"] = _clean_text_series(_mapped(frame, mapping, "pos"))
    position_numeric = _safe_numeric_series(_mapped(frame, mapping, "pos"))
    integral = position_numeric.notna() & (position_numeric == position_numeric.round())
    out["pos"] = position_numeric.where(integral).astype("Int64")
    out["effect_allele"] = _clean_text_series(_mapped(frame, mapping, "effect_allele")).str.upper()
    out["other_allele"] = _clean_text_series(_mapped(frame, mapping, "other_allele")).str.upper()
    # EA/OA are association semantics. They are not genomic REF/ALT. These
    # fields remain missing until an approved reference-backed process supplies
    # REF/ALT explicitly.
    out["reference_allele"] = pd.NA
    out["alternate_allele"] = pd.NA
    out["effect_allele_frequency"] = _safe_numeric_series(_mapped(frame, mapping, "effect_allele_frequency"))

    pvalue_column = mapping.get("pvalue") or "pvalue"
    pvalue_raw = _safe_numeric_series(_mapped(frame, mapping, "pvalue"))
    observed = int(pvalue_raw.notna().sum())
    if pvalue_scale == "raw":
        # A scale error produces many out-of-range values (about 10% of a -log10 column
        # exceed 1 even under the null); a handful of corrupt values does not.
        contradicting = pvalue_raw[(pvalue_raw < 0) | (pvalue_raw > 1)]
        escalate = (
            len(contradicting) >= scale_contradiction_min_count
            and len(contradicting) >= scale_contradiction_min_fraction * observed
        )
        code = "PVALUE_OUT_OF_RANGE_FOR_RAW_SCALE"
    elif pvalue_scale == "neglog10":
        # -log10(p) is never negative: any negative value means a signed or raw-log column.
        contradicting = pvalue_raw[pvalue_raw < 0]
        escalate = len(contradicting) > 0
        code = "NEGATIVE_NEGLOG10_PVALUE"
    else:
        raise ValueError(f"unsupported pvalue_scale: {pvalue_scale!r}")
    if escalate:
        raise PValueScaleError(
            code=code,
            column=pvalue_column,
            pvalue_scale=pvalue_scale,
            offending=contradicting,
            source_row_ids=out["source_row_id"],
            min_fraction=scale_contradiction_min_fraction,
            min_count=scale_contradiction_min_count,
        )
    # Isolated invalid raw values are kept as-is so QC excludes them with reason invalid_pvalue.
    out["pvalue"] = 10.0 ** (-pvalue_raw) if pvalue_scale == "neglog10" else pvalue_raw

    beta_raw = _safe_numeric_series(_mapped(frame, mapping, "beta"))
    odds_ratio_raw = _safe_numeric_series(_mapped(frame, mapping, "odds_ratio"))
    se_raw = _safe_numeric_series(_mapped(frame, mapping, "se"))
    ci_lower = _safe_numeric_series(_mapped(frame, mapping, "ci_lower"))
    ci_upper = _safe_numeric_series(_mapped(frame, mapping, "ci_upper"))

    if mapping.get("ci") is not None:
        ci_pairs = _mapped(frame, mapping, "ci").map(_parse_ci_pair)
        parsed_lower = pd.to_numeric(ci_pairs.map(lambda item: item[0]), errors="coerce")
        parsed_upper = pd.to_numeric(ci_pairs.map(lambda item: item[1]), errors="coerce")
        ci_lower = ci_lower.fillna(parsed_lower)
        ci_upper = ci_upper.fillna(parsed_upper)

    odds_ratio_used = beta_raw.isna() & odds_ratio_raw.notna() & (odds_ratio_raw > 0)
    beta = beta_raw.where(~odds_ratio_used, odds_ratio_raw.map(lambda value: math.log(value) if pd.notna(value) and value > 0 else pd.NA))
    effect_is_or = odds_ratio_used

    computed_se = pd.Series(
        [
            _compute_se_from_ci(bool(is_or), lower if pd.notna(lower) else None, upper if pd.notna(upper) else None)
            for is_or, lower, upper in zip(effect_is_or, ci_lower, ci_upper)
        ],
        index=frame.index,
        dtype="float64",
    )
    se = se_raw.fillna(computed_se)
    zscore = beta / se

    out["beta"] = beta
    out["odds_ratio"] = odds_ratio_raw
    out["se"] = se
    out["ci_lower"] = ci_lower
    out["ci_upper"] = ci_upper
    out["zscore"] = zscore
    out["n_snp"] = _safe_numeric_series(_mapped(frame, mapping, "n_snp")).round().astype("Int64")
    out["n_study"] = n_study
    out["n_cases"] = pd.Series(n_cases, index=frame.index, dtype="object") if per_variant_n else n_cases
    out["n_controls"] = pd.Series(n_controls, index=frame.index, dtype="object") if per_variant_n else n_controls
    out["neff"] = pd.Series(neff, index=frame.index, dtype="object") if per_variant_n else neff
    out["total_n"] = pd.Series(total_n, index=frame.index, dtype="object") if per_variant_n else total_n
    out["sample_size_source"] = (pd.Series(sample_size_source, index=frame.index, dtype="object")
                                 if per_variant_n else sample_size_source)
    out["study_type"] = study_type
    out["phenotype_name"] = phenotype_name
    out["genome_build"] = genome_build
    out["source_file"] = source_file
    out["harmonization_status"] = "harmonized"
    out["qc_status"] = "not_run"

    summary = {
        "input_row_count": int(len(frame)),
        "harmonized_row_count": int(len(out)),
        "missing_beta_count": int(out["beta"].isna().sum()),
        "missing_se_count": int(out["se"].isna().sum()),
        "used_odds_ratio_count": int(odds_ratio_used.sum()),
        "used_ci_for_se_count": int((se_raw.isna() & pd.notna(computed_se)).sum()),
        "pvalue_scale": pvalue_scale,
        "pvalue_scale_contradiction_count": int(len(contradicting)),
        "p_from_neglog10p_count": int(pvalue_raw.notna().sum()) if pvalue_scale == "neglog10" else 0,
        "non_integer_position_count": int((position_numeric.notna() & ~integral).sum()),
        "study_type": study_type,
        "genome_build": genome_build,
        "sample_size_source": "per_variant" if per_variant_n else SAMPLE_SIZE_STUDY_LEVEL,
        "sample_size_status_counts": (
            {status: int(sum(1 for item in sample_size_source if item == status)) for status in
             (SAMPLE_SIZE_PER_VARIANT, SAMPLE_SIZE_PER_VARIANT_MISSING, SAMPLE_SIZE_PER_VARIANT_INVALID)}
            if per_variant_n else {SAMPLE_SIZE_STUDY_LEVEL: int(len(frame))}
        ),
    }

    out = out.reindex(columns=HARMONIZED_FIELDS)
    for column in HARMONIZED_FIELDS:
        out[column] = _stringify_series(out[column])
    return HarmonizationResult(frame=out, summary=summary)
