"""Contract for independently reported scientific, agent, model, and compute metrics."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import Field

from .base import ArtifactRefV1, ContractModel, ProvenanceLinkV1, ToolIdentityV1
from .provenance import MachineEnvironmentV1, ModelIdentityV1


class BenchmarkSuite(StrEnum):
    SCIENTIFIC = "SCIENTIFIC"
    AGENT = "AGENT"
    MODEL = "MODEL"
    COMPUTE = "COMPUTE"
    END_TO_END = "END_TO_END"


class MetricDirection(StrEnum):
    HIGHER_IS_BETTER = "HIGHER_IS_BETTER"
    LOWER_IS_BETTER = "LOWER_IS_BETTER"
    TARGET_IS_BEST = "TARGET_IS_BEST"
    DESCRIPTIVE = "DESCRIPTIVE"


class BenchmarkMetricV1(ContractModel):
    metric_name: str = Field(min_length=1)
    value: float | int | str | bool
    unit: str | None = None
    direction: MetricDirection
    target: float | int | None = None
    notes: str | None = None


class BenchmarkControlsV1(ContractModel):
    dataset: ArtifactRefV1
    truth_set: ArtifactRefV1 | None = None
    prompt_version: str | None = None
    model: ModelIdentityV1 | None = None
    tool_versions: list[ToolIdentityV1] = Field(default_factory=list)
    configuration: ArtifactRefV1
    timeout_seconds: int = Field(ge=1)
    retry_limit: int = Field(ge=0)
    allowed_actions: list[str] = Field(default_factory=list)
    machine: MachineEnvironmentV1
    execution_backend: str = Field(min_length=1)
    random_seed: int | None = None


class BenchmarkResultV1(ContractModel):
    schema_version: str = "benchmark_result.v1"
    benchmark_run_id: str = Field(min_length=1)
    suite: BenchmarkSuite
    case_id: str = Field(min_length=1)
    started_at: datetime
    finished_at: datetime
    controls: BenchmarkControlsV1
    metrics: list[BenchmarkMetricV1] = Field(min_length=1)
    passed_predefined_gate: bool | None = None
    failure_reason: str | None = None
    raw_results: list[ArtifactRefV1] = Field(default_factory=list)
    provenance: ProvenanceLinkV1
