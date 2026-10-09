from types import SimpleNamespace

from gwas_agentic_ai.benchmarks.build_resolver import (
    BuildBenchmarkCaseV1,
    run_build_resolver_cases,
)
from gwas_agentic_ai.contracts.base import ArtifactRefV1, ProvenanceLinkV1
from gwas_agentic_ai.contracts.build import BuildConfidence, BuildResolutionStatus, BuildResolutionV1
from gwas_agentic_ai.contracts.enums import GateDecision, GenomeBuild
from gwas_agentic_ai.tools.build_resolver import BuildGateOutcome


def test_benchmark_records_per_case_without_global_score(now):
    artifact = ArtifactRefV1(
        artifact_id="input",
        role="summary_statistics",
        uri="file:///controlled/input.tsv",
        sha256="a" * 64,
    )
    result = BuildResolutionV1(
        resolution_id="resolution",
        input_artifact=artifact,
        status=BuildResolutionStatus.RESOLVED,
        genome_build=GenomeBuild.GRCH37,
        confidence=BuildConfidence.HIGH,
        method="metadata",
        gate_decision=GateDecision.PROCEED,
        provenance=ProvenanceLinkV1(run_id="run", recorded_at=now),
    )
    port = SimpleNamespace(resolve=lambda _request: result)
    case = BuildBenchmarkCaseV1(
        fixture_id="fixture",
        expected_build=GenomeBuild.GRCH37,
        expected_decision=BuildGateOutcome.ALLOW_NEXT_STAGE,
    )
    records = run_build_resolver_cases(port, [case], lambda _case: SimpleNamespace())
    assert len(records) == 1
    assert records[0].correct is True
    assert "accuracy" not in type(records[0]).model_fields
