from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest
import yaml

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ReferenceIdentityV1
from gwas_agentic_ai.contracts.build import BuildConfidence
from gwas_agentic_ai.contracts.enums import GenomeBuild
from gwas_agentic_ai.tools.build_resolver import (
    BuildGateOutcome,
    BuildGatePolicyV1,
    BuildReferenceInputV1,
    BuildResolverOptionsV1,
    BuildResolverRequestV1,
    GenomeBuildResolverAdapter,
    evaluate_build_gate,
)


CASES = [
    "coordinate_grch37_howard_candidate",
    "coordinate_grch38_pending",
    "coordinate_insufficient_evaluable",
    "coordinate_near_tie",
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def reference_input(entry: dict, build: GenomeBuild) -> BuildReferenceInputV1:
    path = Path(entry["path"])
    checksum = entry["sha256"]
    assert sha256(path) == checksum
    artifact = ArtifactRefV1(
        artifact_id=f"{entry['reference_id']}:file",
        role="build_coordinate_reference",
        uri=path.resolve().as_uri(),
        sha256=checksum,
        size_bytes=path.stat().st_size,
    )
    identity = ReferenceIdentityV1(
        reference_id=entry["reference_id"],
        name=entry["name"],
        version=entry["version"],
        genome_build=build.value,
        source_uri=entry.get("source_uri"),
        artifacts=[artifact],
    )
    return BuildReferenceInputV1(
        genome_build=build,
        path=path,
        identity=identity,
        verify_checksum=True,
    )


@pytest.mark.scientific_external
@pytest.mark.parametrize("fixture_id", CASES)
def test_coordinate_case_with_validated_external_bundle(fixture_id):
    configuration_path = os.environ.get("GWAS_BUILD_VALIDATED_COORDINATE_CASES")
    if not configuration_path:
        pytest.skip("no independently reviewed coordinate-case configuration supplied")
    config = yaml.safe_load(Path(configuration_path).read_text(encoding="utf-8"))
    if config.get("review_status") != "APPROVED_FOR_SCIENTIFIC_VALIDATION":
        pytest.skip("external coordinate-case configuration is not approved")
    case = config.get("cases", {}).get(fixture_id)
    if case is None:
        pytest.skip(f"validated external case is unavailable: {fixture_id}")

    summary = Path(case["input_path"])
    assert sha256(summary) == case["input_sha256"]
    references = config["references"]
    result = GenomeBuildResolverAdapter(
        implementation_root=os.environ.get("GWAS_BUILD_AGENT_ROOT")
    ).resolve(
        BuildResolverRequestV1(
            run_id=f"scientific:{fixture_id}",
            resolution_id=f"scientific:{fixture_id}",
            summary_path=summary,
            grch37_reference=reference_input(references["GRCh37"], GenomeBuild.GRCH37),
            grch38_reference=reference_input(references["GRCh38"], GenomeBuild.GRCH38),
            options=BuildResolverOptionsV1(
                infer_coordinates=True,
                sample_size=case.get("sample_size", 10_000),
                min_evaluable=case.get("min_evaluable", 1_000),
                min_match_rate=case.get("min_match_rate", 0.70),
                min_match_rate_difference=case.get("min_match_rate_difference", 0.10),
            ),
            gate_policy=BuildGatePolicyV1(
                policy_id="phase2a-conservative-high-confidence",
                proceed_confidences=frozenset({BuildConfidence.HIGH}),
            ),
        )
    )
    expected_build = case.get("expected_build")
    assert result.genome_build == (GenomeBuild(expected_build) if expected_build else None)
    assert evaluate_build_gate(result).outcome == BuildGateOutcome(case["expected_decision"])
