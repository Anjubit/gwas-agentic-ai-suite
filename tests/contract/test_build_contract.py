import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.build import (
    BuildConfidence,
    BuildResolutionStatus,
    BuildResolutionV1,
)
from gwas_agentic_ai.contracts.enums import GateDecision, GenomeBuild


def make_result(artifact, provenance, **updates):
    values = dict(
        resolution_id="resolution-1",
        input_artifact=artifact,
        status=BuildResolutionStatus.RESOLVED,
        genome_build=GenomeBuild.GRCH37,
        confidence=BuildConfidence.HIGH,
        method="authoritative-adapter",
        gate_decision=GateDecision.PROCEED,
        provenance=provenance,
    )
    values.update(updates)
    return BuildResolutionV1(**values)


@pytest.mark.parametrize(
    "status",
    [BuildResolutionStatus.UNKNOWN, BuildResolutionStatus.AMBIGUOUS, BuildResolutionStatus.CONFLICT],
)
def test_unresolved_build_cannot_proceed(status, artifact, provenance):
    with pytest.raises(ValidationError):
        make_result(
            artifact,
            provenance,
            status=status,
            genome_build=None,
            confidence=BuildConfidence.NOT_APPLICABLE,
            gate_decision=GateDecision.PROCEED,
        )


def test_resolved_build_requires_explicit_build(artifact, provenance):
    with pytest.raises(ValidationError):
        make_result(artifact, provenance, genome_build=None)


def test_grch36_cannot_currently_proceed(artifact, provenance):
    with pytest.raises(ValidationError):
        make_result(artifact, provenance, genome_build=GenomeBuild.GRCH36)
