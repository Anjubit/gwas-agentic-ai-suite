"""Palindromic (A/T, C/G) SNP policy (gwas-agentic-ai audit M1/M2).

Default: palindromes are quarantined with their original alleles and statistics. The optional
EAF rule resolves strand only when study and reference MAF are <= the threshold (default 0.42).
"""

from __future__ import annotations

import pandas as pd
import pytest

from gwas_pipeline.palindromes import (
    ReferenceAlleleFrequency,
    apply_palindrome_policy,
    decide_palindrome,
    is_palindromic,
)

REF_C_ALT_G_LOW = ReferenceAlleleFrequency(ref="C", alt="G", alt_frequency=0.12)


@pytest.mark.parametrize(("a", "b", "expected"), [("A", "T", True), ("C", "G", True), ("G", "C", True), ("A", "G", False), ("AT", "TA", False)])
def test_is_palindromic(a, b, expected):
    assert is_palindromic(a, b) is expected


def test_rule_disabled_quarantines():
    decision = decide_palindrome("C", "G", 0.88, REF_C_ALT_G_LOW, enabled=False, maf_threshold=0.42)
    assert decision.resolution == "quarantined"
    assert decision.detail == "eaf_rule_disabled"


def test_forward_strand_effect_allele_is_ref_is_swapped():
    # EA=C=REF with EAF 0.88 ~ 1-AF(ALT)=0.88: forward strand; align EA to ALT.
    decision = decide_palindrome("C", "G", 0.88, REF_C_ALT_G_LOW, enabled=True, maf_threshold=0.42)
    assert (decision.resolution, decision.detail) == ("resolved_eaf", "forward_strand")
    assert (decision.effect_allele, decision.other_allele) == ("G", "C")
    assert decision.flip_statistics is True
    assert decision.transformation == "ALLELE_SWAP"


def test_reverse_strand_is_complemented_without_flipping_statistics():
    # EA=C with EAF 0.12: on the forward strand C would be ~0.88, so the study is on the
    # reverse strand; its effect allele is G (=ALT) on the forward strand.
    decision = decide_palindrome("C", "G", 0.12, REF_C_ALT_G_LOW, enabled=True, maf_threshold=0.42)
    assert (decision.resolution, decision.detail) == ("resolved_eaf", "reverse_strand")
    assert (decision.effect_allele, decision.other_allele) == ("G", "C")
    assert decision.flip_statistics is False
    assert decision.transformation == "STRAND_COMPLEMENT"


def test_forward_strand_already_aligned_is_unchanged():
    decision = decide_palindrome("G", "C", 0.12, REF_C_ALT_G_LOW, enabled=True, maf_threshold=0.42)
    assert decision.transformation == "NO_CHANGE"
    assert decision.flip_statistics is False


def test_reverse_strand_ref_effect_allele_swaps_and_complements():
    decision = decide_palindrome("G", "C", 0.88, REF_C_ALT_G_LOW, enabled=True, maf_threshold=0.42)
    assert (decision.detail, decision.transformation, decision.flip_statistics) == ("reverse_strand", "SWAP_AND_COMPLEMENT", True)
    assert (decision.effect_allele, decision.other_allele) == ("G", "C")


@pytest.mark.parametrize(
    ("eaf", "reference", "detail"),
    [
        (0.49, REF_C_ALT_G_LOW, "study_maf_above_threshold"),
        (0.43, REF_C_ALT_G_LOW, "study_maf_above_threshold"),
        (0.12, ReferenceAlleleFrequency(ref="C", alt="G", alt_frequency=0.497), "reference_maf_above_threshold"),
        (None, REF_C_ALT_G_LOW, "missing_eaf"),
        (0.12, None, "no_reference_af"),
        (0.12, ReferenceAlleleFrequency(ref="A", alt="T", alt_frequency=0.12), "reference_alleles_differ"),
    ],
)
def test_ambiguous_cases_are_quarantined(eaf, reference, detail):
    decision = decide_palindrome("C", "G", eaf, reference, enabled=True, maf_threshold=0.42)
    assert (decision.resolution, decision.detail) == ("quarantined", detail)


def test_maf_threshold_is_inclusive():
    decision = decide_palindrome("G", "C", 0.42, ReferenceAlleleFrequency("C", "G", 0.40), enabled=True, maf_threshold=0.42)
    assert decision.resolution == "resolved_eaf"


def test_policy_restores_original_values_for_quarantined_palindromes():
    before = pd.DataFrame(
        {"source_row_id": ["r1", "r2"], "chr": ["1", "1"], "pos": [10, 20],
         "effect_allele": ["A", "A"], "other_allele": ["T", "G"],
         "effect_allele_frequency": ["0.2", "0.2"], "beta": ["0.1", "0.1"], "odds_ratio": ["NA", "NA"], "zscore": ["2", "2"]}
    )
    # What GWASLab wrote after its (strand-guessing) swap of both rows.
    after = before.assign(
        effect_allele=["T", "G"], other_allele=["A", "A"], effect_allele_frequency=[0.8, 0.8],
        beta=[-0.1, -0.1], zscore=[-2.0, -2.0], allele_transformation=["ALLELE_SWAP", "ALLELE_SWAP"],
        reference_alignment_status=["ALLELE_SWAP_REQUIRED", "ALLELE_SWAP_REQUIRED"],
    )
    out, summary = apply_palindrome_policy(before, after, enabled=False, maf_threshold=0.42, reference_lookup=None)
    pal = out.set_index("source_row_id").loc["r1"]
    assert (pal["effect_allele"], pal["other_allele"]) == ("A", "T")
    assert float(pal["beta"]) == pytest.approx(0.1)
    assert float(pal["effect_allele_frequency"]) == pytest.approx(0.2)
    assert float(pal["zscore"]) == pytest.approx(2.0)
    assert pal["palindrome_resolution"] == "quarantined"
    assert pal["allele_transformation"] == "NOT_APPLIED_PALINDROMIC"
    assert pal["reference_alignment_status"] == "PALINDROMIC_AMBIGUOUS"
    control = out.set_index("source_row_id").loc["r2"]
    assert (control["effect_allele"], float(control["beta"])) == ("G", -0.1)
    assert control["palindrome_resolution"] == "not_palindromic"
    assert summary == {"palindromic": 1, "quarantined": 1, "resolved_eaf": 0, "details": {"eaf_rule_disabled": 1}}


def test_policy_applies_resolution_from_original_values():
    before = pd.DataFrame(
        {"source_row_id": ["r1"], "chr": ["1"], "pos": [226015532], "effect_allele": ["C"], "other_allele": ["G"],
         "effect_allele_frequency": ["0.88"], "beta": ["0.1"], "odds_ratio": ["1.2"], "zscore": ["2"]}
    )
    after = before.assign(effect_allele=["G"], other_allele=["C"], beta=[-0.1])

    def lookup(chrom, pos, alleles):
        assert (chrom, pos, set(alleles)) == ("1", 226015532, {"C", "G"})
        return REF_C_ALT_G_LOW

    out, summary = apply_palindrome_policy(before, after, enabled=True, maf_threshold=0.42, reference_lookup=lookup)
    row = out.iloc[0]
    assert (row["effect_allele"], row["other_allele"]) == ("G", "C")
    assert float(row["beta"]) == pytest.approx(-0.1)
    assert float(row["effect_allele_frequency"]) == pytest.approx(0.12)
    assert float(row["odds_ratio"]) == pytest.approx(1 / 1.2)
    assert float(row["zscore"]) == pytest.approx(-2.0)
    assert row["palindrome_resolution"] == "resolved_eaf"
    assert float(row["palindrome_reference_af"]) == pytest.approx(0.12)
    assert summary["resolved_eaf"] == 1


def test_reference_mismatch_is_never_relabelled_or_resolved():
    # A C/G row where neither allele matches the reference is a mismatch first (wrong
    # build/position evidence); the palindrome policy must not mask it.
    before = pd.DataFrame(
        {"source_row_id": ["r1"], "chr": ["1"], "pos": [226580387], "effect_allele": ["C"], "other_allele": ["G"],
         "effect_allele_frequency": ["0.12"], "beta": ["0.1"], "odds_ratio": ["NA"], "zscore": ["2"]}
    )
    after = before.assign(reference_alignment_status=["REFERENCE_MISMATCH"], allele_transformation=["NO_CHANGE"])
    out, summary = apply_palindrome_policy(
        before, after, enabled=True, maf_threshold=0.42, reference_lookup=lambda *_: REF_C_ALT_G_LOW
    )
    row = out.iloc[0]
    assert row["reference_alignment_status"] == "REFERENCE_MISMATCH"
    assert (row["palindrome_resolution"], row["palindrome_decision"]) == ("quarantined", "reference_mismatch")
    assert (row["effect_allele"], float(row["beta"])) == ("C", 0.1)


def test_policy_preserves_numeric_column_dtypes():
    # Regression (Phase 2B rerun): writing Python floats upcast GWASLab's float32 EAF column,
    # changing the written text of every non-palindromic row (0.26683 -> 0.2668299973011017).
    import numpy as np

    before = pd.DataFrame(
        {"source_row_id": ["r1", "r2"], "chr": ["1", "1"], "pos": [10, 20],
         "effect_allele": ["A", "C"], "other_allele": ["T", "T"],
         "effect_allele_frequency": ["0.2", "0.26683"], "beta": ["0.1", "0.1"], "odds_ratio": ["NA", "NA"], "zscore": ["2", "2"]}
    )
    after = before.assign(
        effect_allele_frequency=np.array([0.8, 0.26683], dtype="float32"),
        beta=np.array([-0.1, 0.1], dtype="float64"),
    )
    out, _ = apply_palindrome_policy(before, after, enabled=False, maf_threshold=0.42, reference_lookup=None)
    assert out["effect_allele_frequency"].dtype == np.float32
    assert out["beta"].dtype == np.float64
    assert out.loc[1, "effect_allele_frequency"] == np.float32(0.26683)
    assert out.loc[0, "effect_allele_frequency"] == np.float32(0.2)
