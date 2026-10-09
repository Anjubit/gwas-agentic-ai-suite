"""Per-variant sample size (gwas-agentic-ai Howard accuracy finding, 2026-10-06).

When n_cases/n_controls columns are mapped, each row keeps its own counts (neff/total_n per row); a missing or
non-integer count excludes the row with a reason. Study-level counts are used only when no N columns are mapped.
"""

from __future__ import annotations

import pandas as pd
import pytest

from gwas_pipeline.harmonize import harmonize_rows
from gwas_pipeline.mapping import resolve_mapping
from gwas_pipeline.qc import apply_qc

STUDY = {"study_type": "case_control", "phenotype_name": "fixture", "genome_build": "GRCh37",
         "n_cases": 246363, "n_controls": 561190}
BASE = {"snp_id": "id", "chr": "c", "pos": "bp", "effect_allele": "a1", "other_allele": "a2", "pvalue": "p",
        "beta": "b", "se": "s"}
QC = {"required_fields": ["chr", "pos", "effect_allele", "other_allele", "pvalue"], "thresholds": {}}


def _frame(cases: list[str], controls: list[str]) -> pd.DataFrame:
    n = len(cases)
    return pd.DataFrame({
        "id": [f"rs{i}" for i in range(1, n + 1)], "c": ["1"] * n, "bp": [str(100 * i) for i in range(1, n + 1)],
        "a1": ["A"] * n, "a2": ["G"] * n, "p": ["0.01"] * n, "b": ["0.1"] * n, "s": ["0.01"] * n,
        "Nca": cases, "Nco": controls,
    })


def _harmonize(frame: pd.DataFrame, per_variant: bool = True):
    mapping = {**BASE, **({"n_cases": "Nca", "n_controls": "Nco"} if per_variant else {})}
    return harmonize_rows(frame, mapping, STUDY, "f.tsv", pvalue_scale="raw")


def test_per_variant_counts_survive_row_by_row():
    result = _harmonize(_frame(["248747", "121198", "247750"], ["563180", "329421", "556822"]))
    out = result.frame
    assert list(out["n_cases"]) == ["248747", "121198", "247750"]
    assert list(out["n_controls"]) == ["563180", "329421", "556822"]
    assert list(out["total_n"]) == ["811927", "450619", "804572"]
    expected_neff = [4.0 / (1 / a + 1 / b) for a, b in ((248747, 563180), (121198, 329421), (247750, 556822))]
    assert [float(value) for value in out["neff"]] == pytest.approx(expected_neff, rel=1e-11)
    assert set(out["sample_size_source"]) == {"per_variant"}
    assert result.summary["sample_size_source"] == "per_variant"
    assert result.summary["sample_size_status_counts"] == {"per_variant": 3, "per_variant_missing": 0,
                                                           "per_variant_invalid": 0}


def test_integral_decimal_counts_are_the_same_value_not_rounded():
    out = _harmonize(_frame(["248747.0"], ["563180"])).frame
    assert out["n_cases"].iloc[0] == "248747" and out["sample_size_source"].iloc[0] == "per_variant"


@pytest.mark.parametrize("case,control,status", [
    ("", "563180", "per_variant_missing"), ("NA", "563180", "per_variant_missing"),
    ("248747.5", "563180", "per_variant_invalid"), ("0", "563180", "per_variant_invalid"),
    ("-5", "563180", "per_variant_invalid"), ("many", "563180", "per_variant_invalid"),
    ("248747", "1e400", "per_variant_invalid"),
])
def test_missing_or_invalid_counts_are_never_substituted(case, control, status):
    out = _harmonize(_frame([case], [control])).frame
    assert out["sample_size_source"].iloc[0] == status
    assert (out["n_cases"].iloc[0], out["n_controls"].iloc[0], out["neff"].iloc[0]) == ("NA", "NA", "NA")


def test_missing_and_invalid_counts_are_excluded_with_a_reason():
    frame = _frame(["248747", "", "12.5"], ["563180", "563180", "563180"])
    qc = apply_qc(_harmonize(frame).frame, QC)
    full = qc.harmonized_frame
    assert list(full["qc_passes_filter"]) == ["true", "false", "false"]
    assert list(full["qc_dropped_reason"]) == ["NA", "missing_sample_size", "invalid_sample_size"]
    assert len(qc.filtered_frame) == 1 and qc.filtered_frame["n_cases"].iloc[0] == "248747"


def test_study_level_values_apply_only_when_no_n_columns_are_mapped():
    result = _harmonize(_frame(["248747", "121198"], ["563180", "329421"]), per_variant=False)
    out = result.frame
    assert set(out["n_cases"]) == {"246363"} and set(out["n_controls"]) == {"561190"}
    assert set(out["sample_size_source"]) == {"study_level_fallback"}
    assert result.summary["sample_size_source"] == "study_level_fallback"
    qc = apply_qc(out, QC)
    assert set(qc.harmonized_frame["qc_passes_filter"]) == {"true"}


@pytest.mark.parametrize("mapped", [{"n_cases": "Nca"}, {"n_controls": "Nco"}])
def test_mapping_requires_both_counts_or_neither(mapped):
    columns = ["id", "c", "bp", "a1", "a2", "p", "b", "s", "Nca", "Nco"]
    with pytest.raises(ValueError, match="both n_cases and n_controls"):
        resolve_mapping({**BASE, "pvalue_scale": "raw", **mapped}, columns)
    resolved = resolve_mapping({**BASE, "pvalue_scale": "raw", "n_cases": "Nca", "n_controls": "Nco"}, columns)
    assert (resolved.columns["n_cases"], resolved.columns["n_controls"]) == ("Nca", "Nco")
