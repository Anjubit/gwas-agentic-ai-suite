from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest


pytestmark = [pytest.mark.reference_integration, pytest.mark.slow]


def test_or_inversion_reaches_written_artifact(reference_bundle, tmp_path):
    root = Path(__file__).resolve().parents[1]
    input_path = tmp_path / "or_swap.tsv"
    input_path.write_text(
        "SNP\tCHR\tBP\tEA\tOA\tEAF\tOR\tSE\tP\n"
        "\t1\t226580387\tT\tG\t0.2\t1.2\t0.05\t0.01\n",
        encoding="utf-8",
    )
    mapping_path = tmp_path / "mapping.yaml"
    mapping_path.write_text(
        "snp_id: SNP\nchr: CHR\npos: BP\neffect_allele: EA\n"
        "other_allele: OA\neffect_allele_frequency: EAF\n"
        "odds_ratio: OR\nse: SE\npvalue: P\npvalue_scale: raw\n",
        encoding="utf-8",
    )
    study_path = tmp_path / "study.yaml"
    study_path.write_text(
        "phenotype_name: OR fixture\nstudy_type: continuous\n"
        "genome_build: GRCh37\nn_study: 1000\n",
        encoding="utf-8",
    )
    outdir = tmp_path / "run"
    prefix = "or-swap-canonical-grch37"
    cmd = [
        sys.executable,
        str(root / "scripts" / "run_canonical_grch37.py"),
        "--input",
        str(input_path),
        "--mapping",
        str(mapping_path),
        "--study-config",
        str(study_path),
        "--qc-profile",
        str(root / "configs" / "default_qc_profile.yaml"),
        "--reference-bundle",
        str(reference_bundle),
        "--legacy-root",
        "src",
        "--outdir",
        str(outdir),
        "--output-prefix",
        prefix,
    ]

    proc = subprocess.run(cmd, cwd=root, text=True, capture_output=True)
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr

    written = pd.read_csv(
        outdir / f"{prefix}.harmonized.tsv.gz",
        sep="\t",
        dtype=str,
        keep_default_na=False,
    ).iloc[0]
    assert written["effect_allele"] == "G"
    assert written["other_allele"] == "T"
    assert float(written["odds_ratio"]) == pytest.approx(1 / 1.2)
    assert float(written["beta"]) == pytest.approx(-math.log(1.2))
    assert float(written["effect_allele_frequency"]) == pytest.approx(0.8)
    assert written["allele_transformation"] == "ALLELE_SWAP"


def test_reference_mismatch_is_explicitly_excluded_in_written_artifact(reference_bundle, tmp_path):
    root = Path(__file__).resolve().parents[1]
    input_path = tmp_path / "reference_mismatch.tsv"
    input_path.write_text(
        "SNP\tCHR\tBP\tEA\tOA\tEAF\tBETA\tSE\tP\n"
        "rsMismatch\t1\t226580387\tC\tG\t0.2\t0.1\t0.05\t0.01\n",
        encoding="utf-8",
    )
    mapping_path = tmp_path / "mapping.yaml"
    mapping_path.write_text(
        "snp_id: SNP\nchr: CHR\npos: BP\neffect_allele: EA\n"
        "other_allele: OA\neffect_allele_frequency: EAF\n"
        "beta: BETA\nse: SE\npvalue: P\npvalue_scale: raw\n",
        encoding="utf-8",
    )
    study_path = tmp_path / "study.yaml"
    study_path.write_text(
        "phenotype_name: mismatch fixture\nstudy_type: continuous\n"
        "genome_build: GRCh37\nn_study: 1000\n",
        encoding="utf-8",
    )
    outdir = tmp_path / "run"
    prefix = "reference-mismatch-canonical-grch37"
    cmd = [
        sys.executable,
        str(root / "scripts" / "run_canonical_grch37.py"),
        "--input", str(input_path),
        "--mapping", str(mapping_path),
        "--study-config", str(study_path),
        "--qc-profile", str(root / "configs" / "default_qc_profile.yaml"),
        "--reference-bundle", str(reference_bundle),
        "--legacy-root", "src",
        "--outdir", str(outdir),
        "--output-prefix", prefix,
    ]

    proc = subprocess.run(cmd, cwd=root, text=True, capture_output=True)
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr

    written = pd.read_csv(
        outdir / f"{prefix}.harmonized.tsv.gz",
        sep="\t", dtype=str, keep_default_na=False,
    ).iloc[0]
    assert written["reference_alignment_status"] == "REFERENCE_MISMATCH"
    assert written["qc_passes_filter"] == "false"
    assert "reference_mismatch" in written["qc_dropped_reason"]
    assert "reference_mismatch" in written["review_buckets"]
    filtered = pd.read_csv(outdir / f"{prefix}.filtered.tsv.gz", sep="\t")
    assert filtered.empty
