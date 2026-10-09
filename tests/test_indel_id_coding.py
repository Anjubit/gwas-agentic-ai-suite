"""DL-005: I/D-coded indels and the SNV reference-mismatch gate.

- I/D-coded indels (alleles "I"/"D", as in Howard et al. 2019) are excluded with their own
  reason `indel_id_coding` and are never labelled REFERENCE_MISMATCH.
- If excluded SNV reference mismatches exceed 1% of input rows, `reference_mismatch_gate`
  sets requires_review (possible build/strand problem).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from gwas_pipeline.harmonize import harmonize_rows
from gwas_pipeline.qc import apply_qc, evaluate_reference_mismatch_gate

ROOT = Path(__file__).resolve().parents[1]
STUDY = {"study_type": "quantitative", "phenotype_name": "fixture", "genome_build": "GRCh37"}


def test_id_coded_indels_get_their_own_exclusion_reason():
    frame = pd.DataFrame({
        "id": ["rs1", "chr1_72538425_D", "chr1_77166892_D"], "c": ["1", "1", "1"], "bp": ["100", "72538425", "77166892"],
        "a1": ["A", "I", "D"], "a2": ["G", "D", "I"], "p": ["0.1"] * 3, "b": ["0.1"] * 3, "s": ["0.01"] * 3,
    })
    mapping = {"snp_id": "id", "chr": "c", "pos": "bp", "effect_allele": "a1", "other_allele": "a2", "pvalue": "p", "beta": "b", "se": "s"}
    out = harmonize_rows(frame, mapping, STUDY, "f.tsv", pvalue_scale="raw").frame
    qc = apply_qc(out, {"required_fields": ["pvalue"], "thresholds": {}}).harmonized_frame
    assert qc.loc[0, "qc_dropped_reason"] == "NA"
    for idx in (1, 2):
        assert qc.loc[idx, "qc_dropped_reason"] == "indel_id_coding"
        assert qc.loc[idx, "qc_passes_filter"] == "false"


def _gate_frame(statuses: list[str], total: int) -> pd.DataFrame:
    return pd.DataFrame({"reference_alignment_status": statuses + ["REFERENCE_ALIGNED"] * (total - len(statuses))})


def test_snv_mismatch_gate_threshold_is_strict_and_ignores_id_coded_indels():
    at_threshold = evaluate_reference_mismatch_gate(_gate_frame(["REFERENCE_MISMATCH"], 100), max_fraction=0.01)
    assert (at_threshold["snv_reference_mismatch_rows"], at_threshold["requires_review"]) == (1, False)
    above = evaluate_reference_mismatch_gate(_gate_frame(["REFERENCE_MISMATCH"] * 2, 100), max_fraction=0.01)
    assert above["requires_review"] is True
    assert above["reason"] == "snv_reference_mismatch_fraction_above_threshold"
    indels = evaluate_reference_mismatch_gate(_gate_frame(["INDEL_ID_CODING"] * 40, 100), max_fraction=0.01)
    assert (indels["snv_reference_mismatch_rows"], indels["indel_id_coding_rows"], indels["requires_review"]) == (0, 40, False)


def _run(tmp_path: Path, bundle: Path, body: str) -> tuple[pd.DataFrame, dict]:
    input_path = tmp_path / "input.tsv"
    input_path.write_text("SNP\tCHR\tBP\tA1\tA2\tFREQ\tBETA\tSE\tP\n" + body, encoding="utf-8")
    mapping = tmp_path / "mapping.yaml"
    mapping.write_text("snp_id: SNP\nchr: CHR\npos: BP\neffect_allele: A1\nother_allele: A2\n"
                       "effect_allele_frequency: FREQ\nbeta: BETA\nse: SE\npvalue: P\npvalue_scale: raw\n", encoding="utf-8")
    study = tmp_path / "study.yaml"
    study.write_text("phenotype_name: dl005\nstudy_type: continuous\ngenome_build: GRCh37\nn_study: 1000\n", encoding="utf-8")
    outdir = tmp_path / "run"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_canonical_grch37.py"), "--input", str(input_path),
         "--mapping", str(mapping), "--study-config", str(study),
         "--qc-profile", str(ROOT / "configs" / "default_qc_profile.yaml"), "--reference-bundle", str(bundle),
         "--legacy-root", "src", "--outdir", str(outdir), "--output-prefix", "dl005-canonical-grch37"],
        cwd=ROOT, text=True, capture_output=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    canonical = pd.read_csv(outdir / "dl005-canonical-grch37.harmonized.tsv.gz", sep="\t", dtype=str, keep_default_na=False)
    metrics = json.loads((outdir / "dl005-canonical-grch37.qc_metrics.json").read_text())
    stages = {stage["stage"]: stage["details"] for stage in metrics["stages"]}
    return canonical.set_index("pos", drop=False), stages


# Real Howard 2019 I/D rows (GRCh37) and reference-aligned SNVs.
_HOWARD_LIKE = (
    "rs10047037\t1\t12803557\tT\tC\t0.26683\t0.0011\t0.0096\t0.9\n"
    "rs1\t1\t226580387\tT\tG\t0.83\t-0.022\t0.011\t0.04\n"
    "chr1_72538425_D\t1\t72538425\tI\tD\t0.505\t0.001\t0.004\t0.8\n"
    "chr1_77166892_D\t1\t77166892\tD\tI\t0.853\t0.002\t0.005\t0.7\n"
)


@pytest.mark.reference_integration
@pytest.mark.slow
def test_runner_labels_id_coded_indels_and_they_are_not_mismatches(reference_bundle, tmp_path):
    canonical, stages = _run(tmp_path, reference_bundle, _HOWARD_LIKE)
    for pos in ("72538425", "77166892"):
        assert canonical.loc[pos, "reference_alignment_status"] == "INDEL_ID_CODING"
        assert canonical.loc[pos, "qc_dropped_reason"].split(";")[0] == "indel_id_coding"
        assert "reference_mismatch" not in canonical.loc[pos, "qc_dropped_reason"]
    assert "REFERENCE_MISMATCH" not in set(canonical["reference_alignment_status"])
    gate = stages["reference_mismatch_gate"]
    assert (gate["indel_id_coding_rows"], gate["snv_reference_mismatch_rows"], gate["requires_review"]) == (2, 0, False)


@pytest.mark.reference_integration
@pytest.mark.slow
def test_runner_flags_snv_mismatches_above_one_percent(reference_bundle, tmp_path):
    # 1:226580387 is T on GRCh37: C/G matches neither allele (a genuine SNV mismatch).
    body = _HOWARD_LIKE + "rsMismatch\t1\t226580387\tC\tG\t0.2\t0.1\t0.05\t0.01\n"
    canonical, stages = _run(tmp_path, reference_bundle, body)
    gate = stages["reference_mismatch_gate"]
    assert gate["snv_reference_mismatch_rows"] == 1
    assert gate["requires_review"] is True  # 1 of 5 rows = 20% > 1%
    mismatched = canonical[canonical["reference_alignment_status"] == "REFERENCE_MISMATCH"]
    assert (mismatched["qc_passes_filter"] == "false").all()
