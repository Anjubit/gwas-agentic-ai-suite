from __future__ import annotations

import hashlib
import re

import yaml


def test_truth_registry_has_required_cases_and_valid_local_hashes(build_truth_root):
    manifest = yaml.safe_load((build_truth_root / "manifest.yaml").read_text(encoding="utf-8"))
    fixtures = manifest["fixtures"]
    expected_ids = {
        "explicit_metadata_grch37",
        "explicit_metadata_grch38",
        "header_grch37",
        "header_grch38",
        "filename_only",
        "unknown_build",
        "conflicting_metadata_header",
        "unsupported_other_build",
        "explicit_metadata_grch37_validated",
        "explicit_metadata_grch38_validated",
        "header_grch37_validated",
        "header_grch38_validated",
        "label_coordinate_conflict",
        "coordinate_grch37_howard_candidate",
        "coordinate_grch38_pending",
        "coordinate_insufficient_evaluable",
        "coordinate_near_tie",
    }
    assert {item["fixture_id"] for item in fixtures} == expected_ids
    for fixture in fixtures:
        assert fixture["fixture_class"] in {
            "SYNTHETIC_CONTRACT_FIXTURE",
            "REAL_SCIENTIFIC_VALIDATION_FIXTURE",
        }
        assert re.fullmatch(r"[0-9a-f]{64}", fixture["input_sha256"])
        path_value = fixture["input_path"]
        if not path_value.startswith("env:"):
            path = build_truth_root / path_value
            assert hashlib.sha256(path.read_bytes()).hexdigest() == fixture["input_sha256"]
        if fixture["metadata_path"]:
            metadata = build_truth_root / fixture["metadata_path"]
            assert hashlib.sha256(metadata.read_bytes()).hexdigest() == fixture["metadata_sha256"]


def test_coordinate_placeholders_are_not_executable(build_truth_root):
    manifest = yaml.safe_load((build_truth_root / "manifest.yaml").read_text(encoding="utf-8"))
    coordinate = [item for item in manifest["fixtures"] if item["fixture_id"].startswith("coordinate_")]
    assert len(coordinate) == 4
    assert all(item["execution_enabled"] is False for item in coordinate)
    assert all("VALIDATED" in item["reference_requirement"] for item in coordinate)


def test_synthetic_references_match_registered_hashes(build_truth_root):
    manifest = yaml.safe_load((build_truth_root / "manifest.yaml").read_text(encoding="utf-8"))
    for build in ("GRCh37", "GRCh38"):
        entry = manifest["synthetic_references"][build]
        path = build_truth_root / entry["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]
        assert path.stat().st_size == entry["size_bytes"]


def test_v2_policy_change_is_explicit_and_executable_fixtures_declare_their_inputs(build_truth_root):
    manifest = yaml.safe_load((build_truth_root / "manifest.yaml").read_text(encoding="utf-8"))
    assert manifest["supersedes"] == "phase2a-build-resolution-2026-09-29"
    by_id = {item["fixture_id"]: item for item in manifest["fixtures"]}
    for fixture_id in ("explicit_metadata_grch37", "explicit_metadata_grch38", "header_grch37", "header_grch38"):
        label_only = by_id[fixture_id]
        assert label_only["v1_expected_decision"] == "ALLOW_NEXT_STAGE"
        assert label_only["expected_decision"] == "HUMAN_REVIEW_REQUIRED"
        assert label_only["resolver_options"]["validate_coordinates"] is False
        validated = by_id[f"{fixture_id}_validated"]
        assert validated["input_sha256"] == label_only["input_sha256"]
        assert validated["expected_build"] == label_only["expected_build"]
        assert validated["expected_decision"] == "ALLOW_NEXT_STAGE"
    for fixture in manifest["fixtures"]:
        if fixture["execution_enabled"]:
            assert {"resolver_options", "references"} <= set(fixture)
