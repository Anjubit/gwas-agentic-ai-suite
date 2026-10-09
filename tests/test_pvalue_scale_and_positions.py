"""P-value scale and position integrity (gwas-agentic-ai audit C3 and M9).

The p-value scale is declared in the mapping (``pvalue_scale: raw | neglog10``) and is never
inferred from a column name. Values that contradict the declared scale stop the run with an
escalation instead of being dropped row by row. Positions are never rounded.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from gwas_pipeline.harmonize import PValueScaleError, harmonize_rows
from gwas_pipeline.mapping import resolve_mapping
from gwas_pipeline.qc import apply_qc

STUDY = {"study_type": "quantitative", "phenotype_name": "fixture", "genome_build": "GRCh37"}
COLUMNS = {"snp_id": "id", "chr": "c", "pos": "bp", "effect_allele": "a1", "other_allele": "a2", "beta": "b", "se": "s"}
ROOT = Path(__file__).resolve().parents[1]


def _frame(p_column: str, p_values: list[str], positions: list[str] | None = None) -> pd.DataFrame:
    n = len(p_values)
    return pd.DataFrame(
        {
            "id": [f"rs{i}" for i in range(1, n + 1)],
            "c": ["1"] * n,
            "bp": positions or [str(100 * i) for i in range(1, n + 1)],
            "a1": ["A"] * n,
            "a2": ["G"] * n,
            p_column: p_values,
            "b": ["0.1"] * n,
            "s": ["0.01"] * n,
        }
    )


def _harmonize(frame: pd.DataFrame, p_column: str, scale: str) -> pd.DataFrame:
    return harmonize_rows(frame, {**COLUMNS, "pvalue": p_column}, STUDY, "f.tsv", pvalue_scale=scale).frame


# --- mapping: the scale is explicit -------------------------------------------------------

def test_mapping_requires_an_explicit_pvalue_scale():
    cfg = {"snp_id": "id", "chr": "c", "pos": "bp", "effect_allele": "a1", "other_allele": "a2", "pvalue": "P"}
    with pytest.raises(ValueError, match="pvalue_scale"):
        resolve_mapping(cfg, list(cfg.values()))


def test_mapping_rejects_unknown_pvalue_scale():
    cfg = {"snp_id": "id", "chr": "c", "pos": "bp", "effect_allele": "a1", "other_allele": "a2", "pvalue": "P", "pvalue_scale": "log"}
    with pytest.raises(ValueError, match="pvalue_scale"):
        resolve_mapping(cfg, ["id", "c", "bp", "a1", "a2", "P"])


def test_mapping_exposes_the_declared_scale():
    cfg = {"snp_id": "id", "chr": "c", "pos": "bp", "effect_allele": "a1", "other_allele": "a2", "pvalue": "P", "pvalue_scale": "neglog10"}
    assert resolve_mapping(cfg, ["id", "c", "bp", "a1", "a2", "P"]).pvalue_scale == "neglog10"


# --- scale is never inferred from the column name ---------------------------------------------

def test_log_named_column_declared_raw_is_not_converted():
    out = _harmonize(_frame("log10_p", ["0.5", "0.01"]), "log10_p", "raw")
    assert out["pvalue"].tolist() == ["0.5", "0.01"]


def test_declared_neglog10_is_converted():
    out = _harmonize(_frame("P", ["0.5", "7.3"]), "P", "neglog10")
    assert float(out.loc[0, "pvalue"]) == pytest.approx(10 ** -0.5)
    assert float(out.loc[1, "pvalue"]) == pytest.approx(10 ** -7.3)


# --- value guards (DL-002): column-level contradiction escalates, isolated values are excluded ---

def _neglog10_like(n: int, seed: int = 7) -> list[str]:
    """-log10 of null p-values: about 10% of values exceed 1."""
    import random

    rng = random.Random(seed)
    return [f"{-__import__('math').log10(rng.uniform(1e-12, 1.0)):.4f}" for _ in range(n)]


def test_column_p_holding_neglog10_values_escalates():
    # Audit C3 reproduction on a realistic column: -log10 values in "P" declared raw.
    with pytest.raises(PValueScaleError) as info:
        _harmonize(_frame("P", _neglog10_like(1000)), "P", "raw")
    error = info.value
    assert error.code == "PVALUE_OUT_OF_RANGE_FOR_RAW_SCALE"
    assert error.offending_count >= 50
    assert error.examples[0]["source_row_id"].startswith("row-")


def _with_bad_values(n: int, bad: int) -> list[str]:
    return ["1.5"] * bad + ["0.01"] * (n - bad)


def test_values_above_one_just_under_the_threshold_are_excluded_row_by_row():
    # 9 of 10,000 = 0.09% < 0.1%: isolated invalid values, not a scale contradiction.
    out = _harmonize(_frame("P", _with_bad_values(10_000, 9)), "P", "raw")
    qc = apply_qc(out, {"required_fields": ["pvalue"], "thresholds": {"pvalue_min_exclusive": 0.0, "pvalue_max_inclusive": 1.0}})
    frame = qc.harmonized_frame
    excluded = frame[frame["qc_passes_filter"] == "false"]
    assert len(excluded) == 9
    assert excluded["qc_dropped_reason"].str.contains("invalid_pvalue").all()
    assert excluded["pvalue"].tolist() == ["1.5"] * 9  # source value retained for review


def test_values_above_one_at_the_threshold_escalate():
    # 10 of 10,000 = 0.1% (>= threshold, >= minimum count 5): column-level contradiction.
    with pytest.raises(PValueScaleError) as info:
        _harmonize(_frame("P", _with_bad_values(10_000, 10)), "P", "raw")
    assert info.value.offending_count == 10


def test_threshold_is_configurable():
    out = harmonize_rows(
        _frame("P", _with_bad_values(10_000, 10)), {**COLUMNS, "pvalue": "P"}, STUDY, "f.tsv",
        pvalue_scale="raw", scale_contradiction_min_fraction=0.002,
    ).frame
    assert (out["pvalue"] == "1.5").sum() == 10


def test_isolated_negative_and_missing_raw_values_are_row_exclusions():
    out = _harmonize(_frame("P", ["0.5", "-0.01", "NA", "0.2"]), "P", "raw")
    qc = apply_qc(out, {"required_fields": ["pvalue"], "thresholds": {"pvalue_min_exclusive": 0.0, "pvalue_max_inclusive": 1.0}})
    reasons = qc.harmonized_frame["qc_dropped_reason"].tolist()
    assert "invalid_pvalue" in reasons[1] and "invalid_pvalue" in reasons[2]
    assert reasons[0] == reasons[3] == "NA"


def test_signed_log10_values_declared_neglog10_escalate():
    with pytest.raises(PValueScaleError) as info:
        _harmonize(_frame("log10_p", ["-0.3", "-7.3", "-2"]), "log10_p", "neglog10")
    assert info.value.code == "NEGATIVE_NEGLOG10_PVALUE"
    assert info.value.offending_count == 3


def test_escalation_is_serialisable():
    with pytest.raises(PValueScaleError) as info:
        _harmonize(_frame("P", ["7.3"] * 5), "P", "raw")
    payload = info.value.to_dict()
    assert payload["requires_human_review"] is True
    assert payload["pvalue_scale"] == "raw"
    assert payload["column"] == "P"
    assert payload["threshold"] == {"min_fraction": 0.001, "min_count": 5}
    json.dumps(payload)


# Exact bytes of gwas-agentic-ai benchmarks/truth_sets/harmonisation/fixtures/synthetic_contract_cases.tsv
_SYNTHETIC_CONTRACT_CASES = (
    "fixture_id\tSNP\tCHR\tBP\tEA\tOA\tEAF\tBETA\tOR\tSE\tP\n"
    "03_strand_complement\trsSynthetic03\t1\t100\tA\tC\t0.4\t0.1\tNA\t0.02\t0.05\n"
    "04_swap_complement\trsSynthetic04\t1\t101\tA\tC\t0.4\t0.1\tNA\t0.02\t0.05\n"
    "09_reference_mismatch\trsSynthetic09\t1\t226580387\tA\tC\t0.4\t0.1\tNA\t0.02\t0.05\n"
    "10_duplicate_variant\trsSynthetic10a\t2\t200\tA\tC\t0.4\t0.1\tNA\t0.02\t0.05\n"
    "10_duplicate_variant\trsSynthetic10b\t2\t200\tA\tC\t0.4\t0.1\tNA\t0.02\t0.05\n"
    "11_multiallelic_variant\trsSynthetic11\t2\t201\tAT\tG\t0.4\t0.1\tNA\t0.02\t0.05\n"
    "16_row_order_change\trsSynthetic16a\t2\t300\tA\tC\t0.4\t0.1\tNA\t0.02\t0.05\n"
    "16_row_order_change\trsSynthetic16b\t1\t100\tG\tT\t0.3\t-0.2\tNA\t0.03\t0.01\n"
    "17_missing_required_allele\trsSynthetic17\t1\t400\tNA\tT\t0.4\t0.1\tNA\t0.02\t0.05\n"
    "18_invalid_position\trsSynthetic18\t1\t0\tA\tT\t0.4\t0.1\tNA\t0.02\t0.05\n"
    "19_invalid_p_value\trsSynthetic19\t1\t401\tA\tT\t0.4\t0.1\tNA\t0.02\t1.2\n"
    "20_conflicting_beta_or\trsSynthetic20\t1\t402\tA\tC\t0.4\t0.5\t1.2\t0.02\t0.05\n"
)
_SYNTHETIC_SHA256 = "8c0a8590addd8172f4dda3dd98e45dfd4916147a3c0613083ee2b1db7b789022"


def test_truth_case_19_single_invalid_p_value_is_excluded_not_escalated(tmp_path):
    import hashlib

    from gwas_pipeline.io import read_table

    assert hashlib.sha256(_SYNTHETIC_CONTRACT_CASES.encode()).hexdigest() == _SYNTHETIC_SHA256
    path = tmp_path / "synthetic_contract_cases.tsv"
    path.write_text(_SYNTHETIC_CONTRACT_CASES, encoding="utf-8")
    _columns, frame = read_table(str(path), delimiter="\t")
    mapping = {"snp_id": "SNP", "chr": "CHR", "pos": "BP", "effect_allele": "EA", "other_allele": "OA",
               "effect_allele_frequency": "EAF", "beta": "BETA", "odds_ratio": "OR", "se": "SE", "pvalue": "P"}
    out = harmonize_rows(frame, mapping, STUDY, path.name, pvalue_scale="raw").frame
    qc = apply_qc(out, {"required_fields": ["snp_id", "chr", "pos", "effect_allele", "other_allele", "pvalue"],
                        "thresholds": {"pvalue_min_exclusive": 0.0, "pvalue_max_inclusive": 1.0}})
    row = qc.harmonized_frame.set_index("original_identifier").loc["rsSynthetic19"]
    assert row["qc_passes_filter"] == "false"
    assert row["qc_dropped_reason"] == "invalid_pvalue"
    assert "rsSynthetic19" not in set(qc.filtered_frame["original_identifier"])


# --- positions are never rounded ---------------------------------------------------------------

def test_non_integer_position_is_not_rounded_and_source_text_is_kept():
    out = _harmonize(_frame("P", ["0.5", "0.5", "0.5"], positions=["100", "200.6", "3e2"]), "P", "raw")
    assert out["pos"].tolist() == ["100", "NA", "300"]
    assert out["original_position"].tolist() == ["100", "200.6", "3e2"]


def test_non_integer_position_is_excluded_with_its_own_reason():
    out = _harmonize(_frame("P", ["0.5", "0.5"], positions=["100", "200.6"]), "P", "raw")
    qc = apply_qc(out, {"required_fields": ["snp_id", "chr", "pos"], "thresholds": {}})
    frame = qc.harmonized_frame
    assert frame.loc[0, "qc_passes_filter"] == "true"
    assert frame.loc[1, "qc_passes_filter"] == "false"
    assert "non_integer_position" in frame.loc[1, "qc_dropped_reason"]
    assert len(qc.filtered_frame) == 1
    step = qc.qc_steps.set_index("step").loc["non_integer_position"]
    assert int(step["rows_flagged"]) == 1


# --- runner: escalation artifact, not silent drops ----------------------------------------------

def _run(tmp_path: Path, reference_bundle: Path, body: str, scale: str) -> tuple[subprocess.CompletedProcess, Path]:
    input_path = tmp_path / "input.tsv"
    input_path.write_text("SNP\tCHR\tBP\tEA\tOA\tEAF\tBETA\tSE\tP\n" + body, encoding="utf-8")
    mapping = tmp_path / "mapping.yaml"
    mapping.write_text(
        "snp_id: SNP\nchr: CHR\npos: BP\neffect_allele: EA\nother_allele: OA\n"
        f"effect_allele_frequency: EAF\nbeta: BETA\nse: SE\npvalue: P\npvalue_scale: {scale}\n",
        encoding="utf-8",
    )
    study = tmp_path / "study.yaml"
    study.write_text("phenotype_name: fixture\nstudy_type: continuous\ngenome_build: GRCh37\nn_study: 1000\n", encoding="utf-8")
    outdir = tmp_path / "run"
    cmd = [
        sys.executable, str(ROOT / "scripts" / "run_canonical_grch37.py"),
        "--input", str(input_path), "--mapping", str(mapping), "--study-config", str(study),
        "--qc-profile", str(ROOT / "configs" / "default_qc_profile.yaml"),
        "--reference-bundle", str(reference_bundle), "--legacy-root", "src",
        "--outdir", str(outdir), "--output-prefix", "scale-canonical-grch37",
    ]
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True), outdir


@pytest.mark.reference_integration
@pytest.mark.slow
def test_runner_escalates_scale_mismatch_without_writing_artifacts(reference_bundle, tmp_path):
    proc, outdir = _run(
        tmp_path, reference_bundle,
        "".join(f"rs{i}\t1\t{226580387 + i}\tT\tG\t0.2\t0.1\t0.05\t7.3\n" for i in range(5)), scale="raw",
    )
    assert proc.returncode == 3, proc.stdout + proc.stderr
    escalation = json.loads((outdir / "scale-canonical-grch37.escalation.json").read_text(encoding="utf-8"))
    assert escalation["code"] == "PVALUE_OUT_OF_RANGE_FOR_RAW_SCALE"
    assert escalation["requires_human_review"] is True
    assert not (outdir / "scale-canonical-grch37.harmonized.tsv.gz").exists()


@pytest.mark.reference_integration
@pytest.mark.slow
def test_runner_logs_non_integer_position_as_dropped_variant(reference_bundle, tmp_path):
    proc, outdir = _run(
        tmp_path, reference_bundle,
        "rs1\t1\t226580387\tT\tG\t0.2\t0.1\t0.05\t0.01\n"
        "rs2\t1\t226580387.6\tT\tG\t0.2\t0.1\t0.05\t0.01\n",
        scale="raw",
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    canonical = pd.read_csv(outdir / "scale-canonical-grch37.harmonized.tsv.gz", sep="\t", dtype=str, keep_default_na=False)
    row = canonical.set_index("original_identifier").loc["rs2"]
    assert row["original_position"] == "226580387.6"
    assert row["pos"] == "NA"
    assert row["qc_passes_filter"] == "false"
    assert "non_integer_position" in row["qc_dropped_reason"]
    filtered = pd.read_csv(outdir / "scale-canonical-grch37.filtered.tsv.gz", sep="\t", dtype=str)
    assert "rs2" not in set(filtered["original_identifier"])
