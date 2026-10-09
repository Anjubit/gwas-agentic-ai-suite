"""Palindromic (A/T, C/G) handling through the real runner (audit M1/M2).

For a palindromic SNP, a reference comparison cannot distinguish an allele swap from a strand
flip, so GWASLab's check_ref -> flip_allele_stats correction is a strand guess. The runner must
never publish that guess: by default palindromes keep their ORIGINAL alleles/beta/EAF and are
quarantined for review (reason palindromic_ambiguous). The optional EAF rule (off by default)
resolves only low-MAF palindromes whose EAF agrees with the 1000G reference AF.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
import yaml


pytestmark = [pytest.mark.reference_integration, pytest.mark.slow]
ROOT = Path(__file__).resolve().parents[1]
HEADER = "SNP\tCHR\tBP\tEA\tOA\tEAF\tBETA\tSE\tP\n"

# GRCh37 (human_g1k_v37) reference bases: 1:226580310=A, 1:226580302=C, 1:226580306=T,
# 1:226580387=T (non-palindromic T/G control that GWASLab must still swap).
_DEFAULT_INPUT = HEADER + (
    "rsPalSwapAT\t1\t226580310\tA\tT\t0.2\t0.1\t0.05\t0.01\n"
    "rsPalSwapCG\t1\t226580302\tC\tG\t0.2\t0.1\t0.05\t0.01\n"
    "rsPalAlignedAT\t1\t226580306\tA\tT\t0.2\t0.1\t0.05\t0.01\n"
    "\t1\t226580387\tT\tG\t0.2\t0.1\t0.05\t0.01\n"
)
_DEFAULT_SOURCE = {
    "rsPalSwapAT": ("A", "T", 0.1, 0.2),
    "rsPalSwapCG": ("C", "G", 0.1, 0.2),
    "rsPalAlignedAT": ("A", "T", 0.1, 0.2),
}

# 1000 Genomes phase 3 biallelic C/G sites (REF/ALT, ALT AF) used by the optional EAF rule:
# 226015532 C/G 0.1236; 226037318 C/G 0.1256; 226019774 G/C 0.7436; 226026241 C/G 0.4972.
_EAF_RULE_INPUT = HEADER + (
    "\t1\t226015532\tC\tG\t0.88\t0.1\t0.05\t0.01\n"  # forward strand, EA=REF -> swap
    "\t1\t226037318\tC\tG\t0.12\t0.1\t0.05\t0.01\n"  # reverse strand -> complement
    "\t1\t226019774\tC\tG\t0.74\t0.1\t0.05\t0.01\n"  # forward strand, EA=ALT -> unchanged
    "\t1\t226026241\tG\tC\t0.49\t0.1\t0.05\t0.01\n"  # MAF ~0.5 -> quarantined
    "\t1\t226580387\tT\tG\t0.2\t0.1\t0.05\t0.01\n"   # non-palindromic control
)


def _bundle(request) -> Path:
    value = request.config.getoption("--reference-bundle") or os.getenv("GWAS_HARMONIZATION_REFERENCE_BUNDLE")
    if not value:
        pytest.skip("reference integration test requires --reference-bundle or GWAS_HARMONIZATION_REFERENCE_BUNDLE")
    return Path(value).expanduser().resolve()


def _run(tmp_path: Path, bundle: Path, body: str, *, eaf_rule: bool, prefix: str, extra_args: list[str] | None = None) -> dict[str, pd.DataFrame]:
    input_path = tmp_path / "palindromic.tsv"
    input_path.write_text(body, encoding="utf-8")
    mapping_path = tmp_path / "mapping.yaml"
    mapping_path.write_text(
        "snp_id: SNP\nchr: CHR\npos: BP\neffect_allele: EA\n"
        "other_allele: OA\neffect_allele_frequency: EAF\n"
        "beta: BETA\nse: SE\npvalue: P\npvalue_scale: raw\n",
        encoding="utf-8",
    )
    study_path = tmp_path / "study.yaml"
    study_path.write_text(
        "phenotype_name: palindromic fixture\nstudy_type: continuous\n"
        "genome_build: GRCh37\nn_study: 1000\n",
        encoding="utf-8",
    )
    qc = yaml.safe_load((ROOT / "configs" / "default_qc_profile.yaml").read_text(encoding="utf-8"))
    qc["policies"]["palindrome_eaf_rule"] = {"enabled": eaf_rule, "maf_threshold": 0.42}
    qc_path = tmp_path / "qc.yaml"
    qc_path.write_text(yaml.safe_dump(qc), encoding="utf-8")
    outdir = tmp_path / "run"
    cmd = [
        sys.executable, str(ROOT / "scripts" / "run_canonical_grch37.py"),
        "--input", str(input_path),
        "--mapping", str(mapping_path),
        "--study-config", str(study_path),
        "--qc-profile", str(qc_path),
        "--reference-bundle", str(bundle),
        "--legacy-root", "src",
        "--outdir", str(outdir),
        "--output-prefix", prefix,
        *(extra_args or []),
    ]
    proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr

    def read(name: str) -> pd.DataFrame:
        frame = pd.read_csv(outdir / name, sep="\t", dtype=str, keep_default_na=False)
        return frame.set_index("pos", drop=False)

    import json

    metrics = json.loads((outdir / f"{prefix}.qc_metrics.json").read_text(encoding="utf-8"))
    return {
        "policy": next(stage["details"] for stage in metrics["stages"] if stage["stage"] == "palindrome_policy"),
        "canonical": read(f"{prefix}.harmonized.tsv.gz"),
        "filtered": read(f"{prefix}.filtered.tsv.gz"),
        "review": read(f"{prefix}.review.strand_ambiguous.tsv.gz"),
    }


@pytest.fixture(scope="module")
def default_run(tmp_path_factory, request):
    return _run(tmp_path_factory.mktemp("pal-default"), _bundle(request), _DEFAULT_INPUT,
                eaf_rule=False, prefix="palindromic-canonical-grch37")


@pytest.fixture(scope="module")
def eaf_rule_run(tmp_path_factory, request):
    return _run(tmp_path_factory.mktemp("pal-eaf"), _bundle(request), _EAF_RULE_INPUT,
                eaf_rule=True, prefix="palindromic-eaf-canonical-grch37")


def _by_id(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.set_index("original_identifier", drop=False)


def test_gwaslab_classifies_ref_matching_palindromes_as_swaps_but_they_are_marked_ambiguous(default_run):
    canonical = _by_id(default_run["canonical"])
    for snp in ("rsPalSwapAT", "rsPalSwapCG"):
        # GWASLab's raw strand guess is preserved for provenance...
        assert canonical.loc[snp, "gwaslab_status_after_ref"].endswith("39")
        # ...but the published classification says the orientation is unresolved.
        assert canonical.loc[snp, "reference_alignment_status"] == "PALINDROMIC_AMBIGUOUS"
        assert canonical.loc[snp, "allele_transformation"] == "NOT_APPLIED_PALINDROMIC"


@pytest.mark.parametrize("artifact", ["canonical", "review"])
def test_unresolved_palindromes_keep_source_orientation(default_run, artifact):
    # Formerly a strict xfail documenting audit M1 (commit 8f58071).
    frame = _by_id(default_run[artifact])
    for snp, (ea, oa, beta, eaf) in _DEFAULT_SOURCE.items():
        row = frame.loc[snp]
        assert (row["effect_allele"], row["other_allele"]) == (ea, oa), snp
        assert float(row["beta"]) == pytest.approx(beta), snp
        assert float(row["effect_allele_frequency"]) == pytest.approx(eaf), snp
        assert row["palindrome_resolution"] == "quarantined"
        assert row["palindrome_decision"] == "eaf_rule_disabled"


def test_quarantined_palindromes_are_routed_to_review_with_reason(default_run):
    canonical = _by_id(default_run["canonical"])
    assert set(_DEFAULT_SOURCE) <= set(_by_id(default_run["review"]).index)
    assert not set(_DEFAULT_SOURCE) & set(_by_id(default_run["filtered"]).index)
    for snp in _DEFAULT_SOURCE:
        assert canonical.loc[snp, "qc_passes_filter"] == "false"
        assert "palindromic_ambiguous" in canonical.loc[snp, "qc_dropped_reason"]
        assert "review_strand_ambiguous" in canonical.loc[snp, "review_buckets"]


def test_non_palindromic_swap_still_flips_beta_and_eaf(default_run):
    row = default_run["canonical"].loc["226580387"]
    assert (row["effect_allele"], row["other_allele"]) == ("G", "T")
    assert float(row["beta"]) == pytest.approx(-0.1)
    assert float(row["effect_allele_frequency"]) == pytest.approx(0.8)
    assert row["allele_transformation"] == "ALLELE_SWAP"
    assert row["palindrome_resolution"] == "not_palindromic"


@pytest.mark.parametrize(
    ("pos", "expected"),
    [
        ("226015532", ("G", "C", -0.1, 0.12, "forward_strand", "ALLELE_SWAP")),
        ("226037318", ("G", "C", 0.1, 0.12, "reverse_strand", "STRAND_COMPLEMENT")),
        ("226019774", ("C", "G", 0.1, 0.74, "forward_strand", "NO_CHANGE")),
    ],
)
def test_optional_eaf_rule_resolves_low_maf_palindromes(eaf_rule_run, pos, expected):
    ea, oa, beta, eaf, detail, transformation = expected
    row = eaf_rule_run["canonical"].loc[pos]
    assert (row["effect_allele"], row["other_allele"]) == (ea, oa)
    assert float(row["beta"]) == pytest.approx(beta)
    assert float(row["effect_allele_frequency"]) == pytest.approx(eaf)
    assert (row["palindrome_resolution"], row["palindrome_decision"]) == ("resolved_eaf", detail)
    assert row["allele_transformation"] == transformation
    assert row["reference_alignment_status"] == "PALINDROMIC_RESOLVED_EAF"
    assert "palindromic_ambiguous" not in row["qc_dropped_reason"]
    assert pos not in eaf_rule_run["review"].index


def test_optional_eaf_rule_quarantines_maf_near_half(eaf_rule_run):
    row = eaf_rule_run["canonical"].loc["226026241"]
    assert (row["effect_allele"], row["other_allele"]) == ("G", "C")
    assert float(row["beta"]) == pytest.approx(0.1)
    assert float(row["effect_allele_frequency"]) == pytest.approx(0.49)
    assert (row["palindrome_resolution"], row["palindrome_decision"]) == ("quarantined", "study_maf_above_threshold")
    assert "palindromic_ambiguous" in row["qc_dropped_reason"]
    assert "226026241" in eaf_rule_run["review"].index


def test_optional_eaf_rule_leaves_non_palindromic_swap_unchanged(eaf_rule_run):
    row = eaf_rule_run["canonical"].loc["226580387"]
    assert (row["effect_allele"], float(row["beta"]), float(row["effect_allele_frequency"])) == ("G", pytest.approx(-0.1), pytest.approx(0.8))


@pytest.fixture(scope="module")
def cli_flag_run(tmp_path_factory, request):
    # QC profile says OFF; the run-level flag turns the rule on and must win.
    return _run(tmp_path_factory.mktemp("pal-flag"), _bundle(request), _EAF_RULE_INPUT, eaf_rule=False,
                prefix="palindromic-flag-canonical-grch37", extra_args=["--palindrome-eaf-rule", "on"])


def test_run_flag_overrides_qc_profile_and_is_recorded(cli_flag_run, default_run):
    assert cli_flag_run["policy"]["enabled"] is True
    assert cli_flag_run["policy"]["source"] == "run_flag"
    assert cli_flag_run["canonical"].loc["226015532", "palindrome_resolution"] == "resolved_eaf"
    assert default_run["policy"]["enabled"] is False
    assert default_run["policy"]["source"] == "qc_profile"
