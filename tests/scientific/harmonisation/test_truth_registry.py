from __future__ import annotations

import hashlib
from pathlib import Path

import yaml


def test_harmonisation_truth_registry_is_complete_and_hashes_match():
    root = Path(__file__).resolve().parents[3] / "benchmarks" / "truth_sets" / "harmonisation"
    manifest = yaml.safe_load((root / "manifest.yaml").read_text(encoding="utf-8"))
    fixtures = manifest["fixtures"]

    assert len(fixtures) == 20
    assert len({fixture["fixture_id"] for fixture in fixtures}) == 20
    required = {
        "fixture_id", "classification", "input", "input_sha256", "reference_state",
        "expected_output", "expected_transformation", "expected_qc_status",
        "expected_review_exclusion", "expected_provenance", "scientific_basis",
        "review_status", "reference_requirement",
    }
    for fixture in fixtures:
        assert required <= set(fixture)

    for relative, identity in manifest["fixture_files"].items():
        path = root / "fixtures" / relative
        assert hashlib.sha256(path.read_bytes()).hexdigest() == identity["sha256"]


def test_synthetic_cases_are_not_labelled_as_real_validation():
    root = Path(__file__).resolve().parents[3] / "benchmarks" / "truth_sets" / "harmonisation"
    manifest = yaml.safe_load((root / "manifest.yaml").read_text(encoding="utf-8"))
    for fixture in manifest["fixtures"]:
        if fixture["classification"] == "SYNTHETIC_KNOWN_ANSWER_TEST":
            assert fixture["review_status"] != "REVIEWED_EXECUTED"


def test_reference_registry_includes_the_1000g_af_vcf_and_index():
    # Audit M2: the palindrome EAF rule's reference frequencies are checksummed like every other asset.
    root = Path(__file__).resolve().parents[3] / "benchmarks" / "truth_sets" / "harmonisation"
    registry = yaml.safe_load((root / "reference_checksums.yaml").read_text(encoding="utf-8"))
    by_role = {asset["role"]: asset for asset in registry["assets"]}
    assert by_role["grch37_af"]["sha256"] == "381d2eceacd38edbd1c3d11774ec066cc3b4fcbf76a046159adef5446443b7f2"
    assert by_role["grch37_af"]["size_bytes"] == 1458224240
    assert by_role["grch37_af_index"]["sha256"] == "6d162169c89fa538111654aaf61854a1dd498865408c01edd956222baeacbbf2"
