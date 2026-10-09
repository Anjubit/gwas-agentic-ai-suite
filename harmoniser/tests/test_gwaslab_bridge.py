from __future__ import annotations

import pandas as pd
import pytest

from gwas_pipeline.gwaslab_bridge import (
    GWASLabStateError,
    classify_allele_transformation,
    classify_reference_status,
    map_corrected_state_by_row_id,
    map_status_by_row_id,
)
from gwas_pipeline.harmonize import harmonize_rows
from gwas_pipeline.qc import QCResult, apply_qc
from scripts.run_canonical_grch37 import _apply_review_policy


def test_status_mapping_uses_source_row_id_after_reordering():
    work = pd.DataFrame(
        {
            "source_row_id": ["row-1", "row-2", "row-3"],
            "effect_allele": ["A", "C", "G"],
            "other_allele": ["G", "T", "A"],
        }
    )
    reordered = pd.DataFrame(
        {
            "SNPID": ["row-3", "row-1", "row-2"],
            "STATUS": [300, 100, 200],
        }
    )

    mapped = map_status_by_row_id(work, reordered, target_column="status")

    assert mapped["source_row_id"].tolist() == ["row-1", "row-2", "row-3"]
    assert mapped["status"].tolist() == ["100", "200", "300"]


def test_corrected_state_maps_all_allele_specific_fields_by_row_id():
    work = pd.DataFrame(
        {
            "source_row_id": ["row-1", "row-2"],
            "effect_allele": ["T", "A"],
            "other_allele": ["G", "C"],
            "effect_allele_frequency": [0.8, 0.4],
            "beta": [-0.2, 0.1],
            "odds_ratio": [1.5, 1.1],
            "se": [0.05, 0.02],
            "zscore": [-4.0, 5.0],
            "chr": [1, 2],
            "pos": [10, 20],
            "reference_allele": ["NA", "NA"],
            "alternate_allele": ["NA", "NA"],
        }
    )
    corrected_reordered = pd.DataFrame(
        {
            "SNPID": ["row-2", "row-1"],
            "EA": ["A", "G"],
            "NEA": ["C", "T"],
            "EAF": [0.4, 0.2],
            "BETA": [0.1, 0.2],
            "OR": [1.1, 1 / 1.5],
            "SE": [0.02, 0.05],
            "Z": [5.0, 4.0],
            "CHR": [2, 1],
            "POS": [20, 10],
            "STATUS": [10, 11],
        }
    )

    mapped = map_corrected_state_by_row_id(work, corrected_reordered)

    first = mapped.iloc[0]
    assert first["effect_allele"] == "G"
    assert first["other_allele"] == "T"
    assert first["effect_allele_frequency"] == pytest.approx(0.2)
    assert first["beta"] == pytest.approx(0.2)
    assert first["odds_ratio"] == pytest.approx(1 / 1.5)
    assert first["zscore"] == pytest.approx(4.0)
    assert first["allele_transformation"] == "ALLELE_SWAP"
    assert first["reference_allele"] == "NA"
    assert first["alternate_allele"] == "NA"


def test_ambiguous_row_identity_fails_closed():
    work = pd.DataFrame(
        {
            "source_row_id": ["row-1", "row-2"],
            "effect_allele": ["A", "C"],
            "other_allele": ["G", "T"],
        }
    )
    duplicated = pd.DataFrame(
        {"SNPID": ["row-1", "row-1"], "STATUS": [1, 2]}
    )

    with pytest.raises(GWASLabStateError, match="not unique"):
        map_status_by_row_id(work, duplicated, target_column="status")


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        (("A", "C"), ("A", "C"), "NO_CHANGE"),
        (("A", "C"), ("C", "A"), "ALLELE_SWAP"),
        (("A", "C"), ("T", "G"), "STRAND_COMPLEMENT"),
        (("A", "C"), ("G", "T"), "SWAP_AND_COMPLEMENT"),
    ],
)
def test_transformation_classification(before, after, expected):
    assert classify_allele_transformation(*before, *after) == expected


def test_source_row_identity_precedes_scientific_transformation_and_ref_alt_are_missing():
    raw = pd.DataFrame(
        {
            "SNP": ["rs1", "rs2"],
            "CHR": ["1", "2"],
            "BP": ["10", "20"],
            "EA": ["a", "c"],
            "OA": ["g", "t"],
            "P": ["0.1", "0.2"],
            "BETA": ["0.2", "-0.3"],
        },
        index=[99, 4],
    )
    mapping = {
        "snp_id": "SNP",
        "chr": "CHR",
        "pos": "BP",
        "effect_allele": "EA",
        "other_allele": "OA",
        "pvalue": "P",
        "beta": "BETA",
    }
    study = {
        "study_type": "continuous",
        "phenotype_name": "fixture",
        "genome_build": "GRCh37",
        "n_study": 100,
    }

    result = harmonize_rows(raw, mapping, study, "fixture.tsv", pvalue_scale="raw").frame

    assert result["source_row_id"].tolist() == ["row-000000000001", "row-000000000002"]
    assert result["reference_allele"].tolist() == ["NA", "NA"]
    assert result["alternate_allele"].tolist() == ["NA", "NA"]


def test_palindromic_multiallelic_and_duplicate_rows_require_review():
    frame = pd.DataFrame(
        {
            "source_row_id": ["row-1", "row-2", "row-3", "row-4"],
            "snp_id": ["rs1", "rs2", "rs3", "rs4"],
            "chr": ["1", "1", "2", "2"],
            "pos": ["10", "20", "30", "30"],
            "effect_allele": ["A", "AT", "A", "A"],
            "other_allele": ["T", "G", "C", "C"],
            "pvalue": ["0.1"] * 4,
            "beta": ["0.2"] * 4,
            "odds_ratio": ["NA"] * 4,
            "se": ["0.05"] * 4,
            "effect_allele_frequency": ["0.4"] * 4,
            "n_snp": ["100"] * 4,
            "dbsnp_rsid_match_status": ["confirmed"] * 4,
            "reference_alignment_status": ["REFERENCE_ALIGNED"] * 4,
        }
    )
    qc_cfg = {
        "required_fields": ["snp_id", "chr", "pos", "effect_allele", "other_allele", "pvalue"],
        "thresholds": {
            "pvalue_min_exclusive": 0,
            "pvalue_max_inclusive": 1,
            "effect_allele_frequency_min": 0,
            "effect_allele_frequency_max": 1,
        },
        "policies": {"strand_ambiguous": "flag"},
    }

    reviewed = _apply_review_policy(apply_qc(frame, qc_cfg), QCResult).harmonized_frame

    assert reviewed.loc[0, "qc_passes_filter"] == "false"
    assert "review_strand_ambiguous" in reviewed.loc[0, "review_buckets"]
    assert reviewed.loc[1, "qc_passes_filter"] == "false"
    assert "review_multiallelic_style" in reviewed.loc[1, "review_buckets"]
    assert reviewed.loc[2, "qc_passes_filter"] == "false"
    assert reviewed.loc[3, "qc_passes_filter"] == "false"
    assert "review_duplicate_variant" in reviewed.loc[2, "review_buckets"]


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (1980009, "REFERENCE_ALIGNED"),
        (1980039, "ALLELE_SWAP_REQUIRED"),
        (1980049, "STRAND_COMPLEMENT_REQUIRED"),
        (1980059, "SWAP_AND_COMPLEMENT_REQUIRED"),
        (1980069, "REFERENCE_AMBIGUOUS"),
        (1980089, "REFERENCE_MISMATCH"),
        (1980099, "REFERENCE_NOT_EVALUATED"),
    ],
)
def test_reference_status_classification(status, expected):
    assert classify_reference_status(status) == expected


def test_unexpected_reference_status_fails_closed():
    with pytest.raises(GWASLabStateError, match="Unexpected"):
        classify_reference_status("bad-status")
