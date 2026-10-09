"""Per-fixture build-resolver benchmark records without a composite score."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterable
from enum import StrEnum
from pathlib import Path

from pydantic import Field

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ContractModel, ReferenceIdentityV1
from gwas_agentic_ai.contracts.build import BuildConfidence
from gwas_agentic_ai.contracts.enums import GenomeBuild
from gwas_agentic_ai.tools.build_resolver import (
    BuildGateOutcome,
    BuildGatePolicyV1,
    BuildReferenceInputV1,
    BuildResolverOptionsV1,
    BuildResolverPort,
    BuildResolverRequestV1,
    evaluate_build_gate,
)


class BuildBenchmarkCaseV1(ContractModel):
    schema_version: str = "build_benchmark_case.v1"
    fixture_id: str = Field(min_length=1)
    expected_build: GenomeBuild | None = None
    expected_decision: BuildGateOutcome
    reference_provider: str | None = None


class BenchmarkExecutionStatus(StrEnum):
    PASSED = "PASSED"
    FAILED = "FAILED"
    ERROR = "ERROR"
    SKIPPED = "SKIPPED"


class BuildBenchmarkRecordV1(ContractModel):
    schema_version: str = "build_benchmark_record.v1"
    fixture_id: str = Field(min_length=1)
    expected_build: GenomeBuild | None = None
    observed_build: GenomeBuild | None = None
    expected_decision: BuildGateOutcome
    observed_decision: BuildGateOutcome | None = None
    confidence: BuildConfidence | None = None
    evidence_types: list[str] = Field(default_factory=list)
    runtime_seconds: float = Field(ge=0)
    reference_provider: str | None = None
    execution_status: BenchmarkExecutionStatus
    correct: bool | None
    review_required: bool | None
    error: str | None = None


def run_build_resolver_cases(
    port: BuildResolverPort,
    cases: Iterable[BuildBenchmarkCaseV1],
    request_factory: Callable[[BuildBenchmarkCaseV1], BuildResolverRequestV1],
) -> list[BuildBenchmarkRecordV1]:
    """Run cases independently and retain every failure as a record."""
    records: list[BuildBenchmarkRecordV1] = []
    for case in cases:
        started = time.perf_counter()
        try:
            result = port.resolve(request_factory(case))
            gate = evaluate_build_gate(result)
            correct = (
                result.genome_build == case.expected_build
                and gate.outcome == case.expected_decision
            )
            records.append(
                BuildBenchmarkRecordV1(
                    fixture_id=case.fixture_id,
                    expected_build=case.expected_build,
                    observed_build=result.genome_build,
                    expected_decision=case.expected_decision,
                    observed_decision=gate.outcome,
                    confidence=result.confidence,
                    evidence_types=sorted({item.source for item in result.evidence}),
                    runtime_seconds=time.perf_counter() - started,
                    reference_provider=case.reference_provider,
                    execution_status=(
                        BenchmarkExecutionStatus.PASSED if correct else BenchmarkExecutionStatus.FAILED
                    ),
                    correct=correct,
                    review_required=gate.outcome == BuildGateOutcome.HUMAN_REVIEW_REQUIRED,
                )
            )
        except Exception as exc:
            records.append(
                BuildBenchmarkRecordV1(
                    fixture_id=case.fixture_id,
                    expected_build=case.expected_build,
                    expected_decision=case.expected_decision,
                    runtime_seconds=time.perf_counter() - started,
                    reference_provider=case.reference_provider,
                    execution_status=BenchmarkExecutionStatus.ERROR,
                    correct=False,
                    review_required=False,
                    error=f"{type(exc).__name__}: {exc}",
                )
            )
    return records


def write_jsonl(records: Iterable[BuildBenchmarkRecordV1], output: str | Path) -> Path:
    """Write one analysis-ready JSON object per fixture; no aggregation occurs."""
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record.model_dump(mode="json"), sort_keys=True) + "\n")
    return destination


def truth_fixture_request(
    manifest: dict,
    truth_root: Path,
    fixture: dict,
    policy: BuildGatePolicyV1,
) -> BuildResolverRequestV1:
    """Build the request a truth fixture declares (resolver_options + references, truth set v2)."""
    references: dict[str, BuildReferenceInputV1] = {}
    if fixture.get("references") == "synthetic":
        for build, key in ((GenomeBuild.GRCH37, "grch37_reference"), (GenomeBuild.GRCH38, "grch38_reference")):
            entry = manifest["synthetic_references"][build.value]
            path = truth_root / entry["path"]
            references[key] = BuildReferenceInputV1(
                genome_build=build,
                path=path,
                identity=ReferenceIdentityV1(
                    reference_id=f"synthetic-{build.value.lower()}",
                    name="build truth-set synthetic contract reference",
                    version=str(manifest["truth_set_id"]),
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
    elif fixture.get("references") is not None:
        raise ValueError(f"unsupported truth-fixture references: {fixture.get('references')!r}")
    return BuildResolverRequestV1(
        run_id=f"benchmark:{manifest['truth_set_id']}",
        resolution_id=f"benchmark:{fixture['fixture_id']}",
        summary_path=truth_root / fixture["input_path"],
        metadata_path=(truth_root / fixture["metadata_path"] if fixture["metadata_path"] else None),
        options=BuildResolverOptionsV1(**fixture["resolver_options"]),
        gate_policy=policy,
        **references,
    )
