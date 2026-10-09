from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
import yaml

pytestmark = [pytest.mark.reference_integration, pytest.mark.slow]


def _find_key(data, key):
    if isinstance(data, dict):
        if key in data:
            return data[key]
        for value in data.values():
            found = _find_key(value, key)
            if found is not None:
                return found
    if isinstance(data, list):
        for value in data:
            found = _find_key(value, key)
            if found is not None:
                return found
    return None


def test_canonical_backfill_regression(reference_bundle, tmp_path):
    root = Path(__file__).resolve().parents[1]
    input_path = root / "examples" / "gwas_dbsnp_backfill_focus.tsv"
    mapping = root / "configs" / "validation" / "local_glaucoma_mtag_mapping.yaml"
    study = root / "configs" / "validation" / "local_glaucoma_mtag_study.runtime.yaml"
    qc = root / "configs" / "default_qc_profile.yaml"
    for p in (input_path, mapping, study, qc):
        if not p.exists():
            pytest.skip(f"collaborator fixture/config not present: {p}")
    outdir = tmp_path / "run"
    prefix = "dbsnp-backfill-focus-canonical-grch37"
    cmd = [
        sys.executable, str(root / "scripts" / "run_canonical_grch37.py"),
        "--input", str(input_path),
        "--mapping", str(mapping),
        "--study-config", str(study),
        "--qc-profile", str(qc),
        "--reference-bundle", str(reference_bundle),
        "--legacy-root", "src",
        "--outdir", str(outdir),
        "--output-prefix", prefix,
    ]
    proc = subprocess.run(cmd, cwd=root, text=True, capture_output=True)
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr

    canonical_h = outdir / f"{prefix}.harmonized.tsv.gz"
    canonical_f = outdir / f"{prefix}.filtered.tsv.gz"
    derived_h = outdir / f"{prefix.replace('-canonical-grch37','-derived-grch38')}.harmonized.tsv.gz"
    derived_f = outdir / f"{prefix.replace('-canonical-grch37','-derived-grch38')}.filtered.tsv.gz"
    metrics = outdir / f"{prefix}.qc_metrics.json"
    metadata = outdir / f"{prefix}.metadata.yaml"
    qc_steps = outdir / f"{prefix}.qc_steps.tsv"
    run_log = outdir / f"{prefix}.run.log"
    for p in (canonical_h, canonical_f, derived_h, derived_f, metrics, metadata, qc_steps, run_log):
        assert p.exists(), f"missing expected artifact: {p}"

    canonical = pd.read_csv(canonical_h, sep="\t", dtype=str, keep_default_na=False)
    assert len(canonical) == 5
    assert len(pd.read_csv(canonical_f, sep="\t")) == 3
    assert len(pd.read_csv(derived_h, sep="\t")) == 5
    assert len(pd.read_csv(derived_f, sep="\t")) == 2

    m = json.loads(metrics.read_text(encoding="utf-8"))
    assert _find_key(m, "dbsnp_confirmed_count") == 1
    assert _find_key(m, "dbsnp_backfilled_count") == 2
    assert _find_key(m, "dbsnp_mismatch_count") == 1
    assert _find_key(m, "dbsnp_no_match_count") == 1
    assert _find_key(m, "qc_passed_rows") == 3
    assert _find_key(m, "qc_excluded_rows") == 2

    md = yaml.safe_load(metadata.read_text(encoding="utf-8"))
    assert _find_key(md, "unmapped_row_count") == 1

    assert canonical["source_row_id"].tolist() == [
        "row-000000000001",
        "row-000000000002",
        "row-000000000003",
        "row-000000000004",
        "row-000000000005",
    ]

    corrected = canonical.loc[canonical["source_row_id"] == "row-000000000002"].iloc[0]
    assert corrected["effect_allele"] == "G"
    assert corrected["other_allele"] == "T"
    assert float(corrected["beta"]) == pytest.approx(0.0220188750943)
    assert float(corrected["zscore"]) == pytest.approx(1.99094288843)
    assert float(corrected["effect_allele_frequency"]) == pytest.approx(0.16725898)
    assert corrected["allele_transformation"] == "ALLELE_SWAP"
    assert corrected["reference_allele"] == "NA"
    assert corrected["alternate_allele"] == "NA"

    # basic_check() sorts rows. Status must follow immutable source_row_id,
    # never dataframe position.
    status_by_row = canonical.set_index("source_row_id")["gwaslab_status_after_ref"].to_dict()
    assert status_by_row["row-000000000001"].endswith("39")
    assert status_by_row["row-000000000002"].endswith("39")
    assert status_by_row["row-000000000003"].endswith("09")

    backfilled = canonical.loc[canonical["source_row_id"] == "row-000000000001"].iloc[0]
    assert backfilled["original_identifier"] == "NA"
    assert backfilled["snp_id"] == "rs1000019"
    assert backfilled["canonical_rsid"] == "rs1000019"
    assert backfilled["identifier_source"] == "dbSNP_GRCh37_backfill"
    assert backfilled["rsid_backfilled"] == "true"

    unchanged = canonical.loc[canonical["source_row_id"] == "row-000000000005"].iloc[0]
    assert unchanged["effect_allele"] == "T"
    assert unchanged["other_allele"] == "C"
    assert float(unchanged["beta"]) == pytest.approx(0.0010961743166666938)
    assert float(unchanged["effect_allele_frequency"]) == pytest.approx(0.26683)
    assert unchanged["allele_transformation"] == "NO_CHANGE"

    palindromic = canonical.loc[canonical["source_row_id"] == "row-000000000004"].iloc[0]
    assert palindromic["qc_strand_ambiguous"] == "true"
    assert palindromic["qc_passes_filter"] == "false"
    assert "review_strand_ambiguous" in palindromic["review_buckets"]
    assert palindromic["dbsnp_rsid_match_status"] == "no_match"
    assert palindromic["canonical_rsid"] == "NA"

    derived = pd.read_csv(derived_h, sep="\t", dtype=str, keep_default_na=False)
    lifted = derived.loc[derived["source_row_id"] == "row-000000000002"].iloc[0]
    assert lifted["chr"] == "1"
    assert lifted["pos"] == "226392686"
    assert lifted["effect_allele"] == "G"
    assert lifted["other_allele"] == "T"
    unmapped = derived.loc[derived["source_row_id"] == "row-000000000005"].iloc[0]
    assert unmapped["chr"] == "NA"
    assert unmapped["pos"] == "NA"
    assert unmapped["gwaslab_status_after_liftover"] == "UNMAPPED_LIFTOVER"
    assert unmapped["qc_passes_filter"] == "false"
