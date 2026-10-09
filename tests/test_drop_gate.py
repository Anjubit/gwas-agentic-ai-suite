"""Excluded-variant gate (gwas-agentic-ai audit M3, decision DL-003).

If more than max_excluded_fraction (default 5%) of input variants are excluded for any reason
other than palindromic quarantine, the QC report sets requires_review with a per-reason breakdown.
Palindromes are reported separately.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from gwas_pipeline.qc import evaluate_drop_gate

ROOT = Path(__file__).resolve().parents[1]


def _frame(reasons: list[str], total: int) -> pd.DataFrame:
    padded = reasons + ["NA"] * (total - len(reasons))
    return pd.DataFrame(
        {
            "qc_dropped_reason": padded,
            "qc_passes_filter": ["false" if reason != "NA" else "true" for reason in padded],
        }
    )


def test_exactly_five_percent_does_not_require_review():
    gate = evaluate_drop_gate(_frame(["invalid_pvalue"] * 3 + ["missing_se"] * 2, 100), max_excluded_fraction=0.05)
    assert gate["excluded_rows"] == 5
    assert gate["excluded_fraction"] == pytest.approx(0.05)
    assert gate["requires_review"] is False
    assert gate["excluded_by_reason"] == {"invalid_pvalue": 3, "missing_se": 2}


def test_above_five_percent_requires_review_with_breakdown():
    gate = evaluate_drop_gate(
        _frame(["invalid_pvalue"] * 4 + ["invalid_chr_or_pos;non_integer_position"] * 2, 100), max_excluded_fraction=0.05
    )
    assert gate["requires_review"] is True
    assert gate["excluded_rows"] == 6
    assert gate["excluded_by_reason"] == {"invalid_pvalue": 4, "invalid_chr_or_pos": 2, "non_integer_position": 2}
    assert gate["reason"] == "excluded_fraction_above_threshold"


def test_palindromes_are_reported_separately_and_do_not_trip_the_gate():
    gate = evaluate_drop_gate(_frame(["palindromic_ambiguous"] * 20 + ["invalid_pvalue"], 100), max_excluded_fraction=0.05)
    assert gate["requires_review"] is False
    assert gate["excluded_rows"] == 1
    assert gate["palindromic_quarantined_rows"] == 20
    assert "palindromic_ambiguous" not in gate["excluded_by_reason"]


def test_palindrome_with_another_exclusion_reason_counts_for_that_reason():
    gate = evaluate_drop_gate(_frame(["invalid_pvalue;palindromic_ambiguous"], 10), max_excluded_fraction=0.05)
    assert gate["excluded_rows"] == 1
    assert gate["excluded_by_reason"] == {"invalid_pvalue": 1}
    assert gate["palindromic_quarantined_rows"] == 1


def test_threshold_is_configurable():
    frame = _frame(["invalid_pvalue"] * 6, 100)
    assert evaluate_drop_gate(frame, max_excluded_fraction=0.10)["requires_review"] is False
    assert evaluate_drop_gate(frame, max_excluded_fraction=0.10)["max_excluded_fraction"] == 0.10


@pytest.mark.reference_integration
@pytest.mark.slow
def test_runner_reports_drop_gate_in_qc_report(reference_bundle, tmp_path):
    input_path = tmp_path / "input.tsv"
    input_path.write_text(
        "SNP\tCHR\tBP\tEA\tOA\tEAF\tBETA\tSE\tP\n"
        "\t1\t226580387\tT\tG\t0.2\t0.1\t0.05\t0.01\n"
        "\t1\t226580387.6\tT\tG\t0.2\t0.1\t0.05\t0.01\n",
        encoding="utf-8",
    )
    mapping = tmp_path / "mapping.yaml"
    mapping.write_text(
        "snp_id: SNP\nchr: CHR\npos: BP\neffect_allele: EA\nother_allele: OA\n"
        "effect_allele_frequency: EAF\nbeta: BETA\nse: SE\npvalue: P\npvalue_scale: raw\n",
        encoding="utf-8",
    )
    study = tmp_path / "study.yaml"
    study.write_text("phenotype_name: gate\nstudy_type: continuous\ngenome_build: GRCh37\nn_study: 1000\n", encoding="utf-8")
    outdir = tmp_path / "run"
    proc = subprocess.run(
        [
            sys.executable, str(ROOT / "scripts" / "run_canonical_grch37.py"),
            "--input", str(input_path), "--mapping", str(mapping), "--study-config", str(study),
            "--qc-profile", str(ROOT / "configs" / "default_qc_profile.yaml"),
            "--reference-bundle", str(reference_bundle), "--legacy-root", "src",
            "--outdir", str(outdir), "--output-prefix", "gate-canonical-grch37",
        ],
        cwd=ROOT, text=True, capture_output=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    metrics = json.loads((outdir / "gate-canonical-grch37.qc_metrics.json").read_text(encoding="utf-8"))
    gate = next(stage for stage in metrics["stages"] if stage["stage"] == "drop_gate")["details"]
    assert gate["requires_review"] is True
    assert gate["total_rows"] == 2
    assert gate["excluded_by_reason"]["non_integer_position"] == 1
