from __future__ import annotations

from dataclasses import dataclass

from gwas_pipeline.config import require_keys


REQUIRED_MAPPING_FIELDS = ["snp_id", "chr", "pos", "effect_allele", "other_allele", "pvalue"]
OPTIONAL_MAPPING_FIELDS = [
    "beta",
    "odds_ratio",
    "se",
    "ci_lower",
    "ci_upper",
    "ci",
    "effect_allele_frequency",
    "n_snp",
    "n_cases",
    "n_controls",
]
# Per-variant case/control counts are mapped together or not at all.
PAIRED_MAPPING_FIELDS = ("n_cases", "n_controls")


PVALUE_SCALES = ("raw", "neglog10")


@dataclass(slots=True)
class ResolvedMapping:
    columns: dict[str, str | None]
    pvalue_scale: str


def resolve_mapping(mapping_cfg: dict, input_columns: list[str]) -> ResolvedMapping:
    require_keys(mapping_cfg, REQUIRED_MAPPING_FIELDS, "mapping config")
    # The p-value scale is declared, never inferred from the column name (audit C3).
    pvalue_scale = mapping_cfg.get("pvalue_scale")
    if pvalue_scale not in PVALUE_SCALES:
        raise ValueError(
            f"mapping config must declare pvalue_scale as one of {list(PVALUE_SCALES)}; got {pvalue_scale!r}."
        )
    lower_lookup = {column.lower(): column for column in input_columns}

    resolved: dict[str, str | None] = {}
    for field in REQUIRED_MAPPING_FIELDS + OPTIONAL_MAPPING_FIELDS:
        raw_name = mapping_cfg.get(field)
        if raw_name in (None, ""):
            resolved[field] = None
            continue
        if not isinstance(raw_name, str):
            raise ValueError(f"Mapping value for '{field}' must be a string or null.")
        if raw_name in input_columns:
            resolved[field] = raw_name
            continue
        match = lower_lookup.get(raw_name.lower())
        if match is None:
            raise ValueError(f"Mapping for '{field}' refers to missing input column '{raw_name}'.")
        resolved[field] = match

    mapped_pair = [field for field in PAIRED_MAPPING_FIELDS if resolved.get(field) is not None]
    if len(mapped_pair) == 1:
        raise ValueError(
            "mapping config must map both n_cases and n_controls (per-variant sample size) or neither; "
            f"only {mapped_pair[0]} is mapped."
        )
    return ResolvedMapping(columns=resolved, pvalue_scale=pvalue_scale)

