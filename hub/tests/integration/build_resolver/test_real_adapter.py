from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ReferenceIdentityV1
from gwas_agentic_ai.provenance.pins import load_tool_pins
from gwas_agentic_ai.contracts.build import BuildConfidence, BuildResolutionStatus
from gwas_agentic_ai.contracts.enums import GateDecision, GenomeBuild
from gwas_agentic_ai.tools.build_resolver import (
    BuildGateOutcome,
    BuildGatePolicyV1,
    BuildReferenceInputV1,
    BuildResolverOptionsV1,
    BuildResolverRequestV1,
    GenomeBuildResolverAdapter,
    evaluate_build_gate,
)

TRUTH_ROOT = Path(__file__).resolve().parents[3] / "benchmarks" / "truth_sets" / "build_resolution"
LABEL_ONLY = BuildResolverOptionsV1(validate_coordinates=False, infer_coordinates=False)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def load_manifest(root: Path) -> dict:
    return yaml.safe_load((root / "manifest.yaml").read_text(encoding="utf-8"))


def executable_fixture_ids() -> list[str]:
    return [item["fixture_id"] for item in load_manifest(TRUTH_ROOT)["fixtures"] if item["execution_enabled"]]


def high_only_policy() -> BuildGatePolicyV1:
    return BuildGatePolicyV1(
        policy_id="phase2a-conservative-high-confidence",
        proceed_confidences=frozenset({BuildConfidence.HIGH}),
    )


def synthetic_reference(manifest: dict, root: Path, build: GenomeBuild) -> BuildReferenceInputV1:
    entry = manifest["synthetic_references"][build.value]
    path = root / entry["path"]
    return BuildReferenceInputV1(
        genome_build=build,
        path=path,
        identity=ReferenceIdentityV1(
            reference_id=f"synthetic-{build.value.lower()}",
            name="build truth-set synthetic contract reference",
            version=manifest["truth_set_id"],
            genome_build=build.value,
            artifacts=[
                ArtifactRefV1(
                    artifact_id=f"synthetic-{build.value.lower()}:file",
                    role="build_coordinate_reference",
                    uri=path.resolve().as_uri(),
                    sha256=entry["sha256"],
                    size_bytes=entry["size_bytes"],
                )
            ],
        ),
        verify_checksum=True,
    )


def request_for_fixture(manifest: dict, root: Path, fixture: dict) -> BuildResolverRequestV1:
    references = {}
    if fixture["references"] == "synthetic":
        references = {
            "grch37_reference": synthetic_reference(manifest, root, GenomeBuild.GRCH37),
            "grch38_reference": synthetic_reference(manifest, root, GenomeBuild.GRCH38),
        }
    return BuildResolverRequestV1(
        run_id=f"run:{fixture['fixture_id']}",
        resolution_id=f"resolution:{fixture['fixture_id']}",
        summary_path=root / fixture["input_path"],
        metadata_path=root / fixture["metadata_path"] if fixture["metadata_path"] else None,
        options=BuildResolverOptionsV1(**fixture["resolver_options"]),
        gate_policy=high_only_policy(),
        **references,
    )


@pytest.mark.parametrize("fixture_id", executable_fixture_ids())
def test_executable_contract_fixtures(fixture_id, resolver_root, build_truth_root):
    manifest = load_manifest(build_truth_root)
    fixture = next(item for item in manifest["fixtures"] if item["fixture_id"] == fixture_id)
    input_path = build_truth_root / fixture["input_path"]
    metadata_path = build_truth_root / fixture["metadata_path"] if fixture["metadata_path"] else None
    input_before = sha256(input_path)
    metadata_before = sha256(metadata_path) if metadata_path else None

    result = GenomeBuildResolverAdapter(implementation_root=resolver_root).resolve(
        request_for_fixture(manifest, build_truth_root, fixture)
    )
    gate = evaluate_build_gate(result)

    expected_build = GenomeBuild(fixture["expected_build"]) if fixture["expected_build"] else None
    assert result.genome_build == expected_build
    assert gate.outcome == BuildGateOutcome(fixture["expected_decision"])
    if "expected_confidence" in fixture:
        assert result.confidence == BuildConfidence(fixture["expected_confidence"])
    if "expected_review_reasons" in fixture:
        assert result.diagnostics["adapter"]["review_reasons"] == fixture["expected_review_reasons"]
    assert result.input_artifact.sha256 == fixture["input_sha256"]
    assert sha256(input_path) == input_before
    assert (sha256(metadata_path) if metadata_path else None) == metadata_before
    assert result.diagnostics["adapter"]["input_immutability_verified"] is True


def test_conflict_preserves_evidence_warnings_and_creates_review(resolver_root, build_truth_root):
    fixture_dir = build_truth_root / "fixtures"
    result = GenomeBuildResolverAdapter(implementation_root=resolver_root).resolve(
        BuildResolverRequestV1(
            run_id="run:conflict",
            resolution_id="resolution:conflict",
            summary_path=fixture_dir / "conflicting_evidence.tsv",
            metadata_path=fixture_dir / "conflicting_evidence.tsv-meta.yaml",
            options=LABEL_ONLY,
            gate_policy=high_only_policy(),
        )
    )
    gate = evaluate_build_gate(result)

    assert result.status == BuildResolutionStatus.CONFLICT
    assert result.gate_decision == GateDecision.HUMAN_REVIEW
    assert {item.source for item in result.evidence} == {"header", "yaml"}
    assert "Strong metadata/header evidence conflicts." in result.warnings
    assert gate.review_request is not None
    assert gate.review_request.blocking is True
    assert gate.review_request.reason.value == "CONFLICTING_BUILD_EVIDENCE"


def test_adapter_records_resolver_and_metadata_provenance(resolver_root, build_truth_root):
    fixture_dir = build_truth_root / "fixtures"
    result = GenomeBuildResolverAdapter(implementation_root=resolver_root).resolve(
        BuildResolverRequestV1(
            run_id="run:provenance",
            resolution_id="resolution:provenance",
            summary_path=fixture_dir / "case_a.tsv",
            metadata_path=fixture_dir / "case_a.tsv-meta.yaml",
            options=LABEL_ONLY,
            gate_policy=high_only_policy(),
        )
    )

    assert result.provenance.tool is not None
    assert result.provenance.tool.name == "gwas-build-agent.GenomeBuildAgent"
    assert result.provenance.tool.version == "1.3.0"
    pin = result.diagnostics["adapter"]["tool_pin"]
    pinned = load_tool_pins()["gwas-build-agent"]
    assert pin["tool"] == "gwas-build-agent" and pin["tag"] == pinned["tag"] and pin["pinned_commit"] == pinned["commit"]
    assert pin["observed_commit"] == result.provenance.tool.git_commit
    assert result.provenance.tool.git_commit
    assert len(result.provenance.input_artifact_ids) == 2
    metadata = result.diagnostics["adapter"]["metadata_artifact"]
    assert metadata["sha256"] == "2196030034c303cf8b5e49d54f1c666aff8f273ba62c6390c89c78310b3e3ece"
    assert result.diagnostics["adapter"]["runtime_seconds"] >= 0


def test_filename_low_confidence_does_not_silently_proceed(resolver_root, build_truth_root):
    result = GenomeBuildResolverAdapter(implementation_root=resolver_root).resolve(
        BuildResolverRequestV1(
            run_id="run:filename",
            resolution_id="resolution:filename",
            summary_path=build_truth_root / "fixtures" / "filename-only-Build37.tsv",
            options=LABEL_ONLY,
            gate_policy=high_only_policy(),
        )
    )
    assert result.status == BuildResolutionStatus.RESOLVED
    assert result.confidence == BuildConfidence.LOW
    assert result.gate_decision == GateDecision.HUMAN_REVIEW


def test_unsupported_other_build_retains_raw_other_evidence(resolver_root, build_truth_root):
    fixture_dir = build_truth_root / "fixtures"
    result = GenomeBuildResolverAdapter(implementation_root=resolver_root).resolve(
        BuildResolverRequestV1(
            run_id="run:unsupported",
            resolution_id="resolution:unsupported",
            summary_path=fixture_dir / "unsupported_build.tsv",
            metadata_path=fixture_dir / "unsupported_build.tsv-meta.yaml",
            options=LABEL_ONLY,
            gate_policy=high_only_policy(),
        )
    )
    assert result.status == BuildResolutionStatus.UNSUPPORTED
    assert result.genome_build is None
    assert result.gate_decision == GateDecision.STOP
    assert result.evidence[0].details["raw_normalized_build"] == "OTHER"


def test_original_mixed_filename_is_not_build_evidence(resolver_root):
    """'build_50' in study_x_mixed_build_50_50.tsv is not a build (build agent 81e9224): no STOP from the name."""
    summary = Path(__file__).resolve().parents[3] / "benchmarks" / "truth_sets" / "build_real" / "study_x_mixed_build_50_50.tsv"
    result = GenomeBuildResolverAdapter(implementation_root=resolver_root).resolve(
        BuildResolverRequestV1(
            run_id="run:mixed-original-name",
            resolution_id="resolution:mixed-original-name",
            summary_path=summary,
            options=LABEL_ONLY,
            gate_policy=high_only_policy(),
        )
    )
    assert not [item for item in result.evidence if item.source == "filename"]
    assert result.status == BuildResolutionStatus.UNKNOWN  # no label at all; coordinates decide (AMBIGUOUS) when enabled
    assert result.gate_decision == GateDecision.HUMAN_REVIEW
