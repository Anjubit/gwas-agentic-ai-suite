"""Validated job specifications for deterministic local/Nextflow/PBS backends."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field, model_validator

from .base import ArtifactRefV1, ContractModel, ProvenanceLinkV1, ReferenceIdentityV1, ToolIdentityV1
from .enums import ResultStatus


class ExecutionBackend(StrEnum):
    LOCAL = "LOCAL"
    NEXTFLOW_LOCAL = "NEXTFLOW_LOCAL"
    PBS_NEXTFLOW = "PBS_NEXTFLOW"


class ComputeWorkflow(StrEnum):
    HARMONISATION = "HARMONISATION"
    POST_GWAS = "POST_GWAS"
    SCIENTIFIC_VALIDATION = "SCIENTIFIC_VALIDATION"
    COMPUTE_BENCHMARK = "COMPUTE_BENCHMARK"


class JobState(StrEnum):
    VALIDATED = "VALIDATED"
    SUBMITTED = "SUBMITTED"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    BLOCKED = "BLOCKED"


class ResourceRequestV1(ContractModel):
    schema_version: str = "resource_request.v1"
    cpus: int = Field(default=1, ge=1, le=256)
    memory_gib: float = Field(default=4, gt=0)
    walltime_minutes: int = Field(default=60, ge=1)
    queue: str | None = None


class ExpectedOutputV1(ContractModel):
    output_id: str = Field(min_length=1)
    role: str = Field(min_length=1)
    contract: str = Field(min_length=1)
    relative_path: str = Field(min_length=1)


class JobSpecV1(ContractModel):
    """No command, argv, script, or shell field is intentionally exposed."""

    schema_version: str = "job_spec.v1"
    job_spec_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    workflow: ComputeWorkflow
    workflow_version: str = Field(min_length=1)
    backend: ExecutionBackend
    inputs: list[ArtifactRefV1] = Field(min_length=1)
    references: list[ReferenceIdentityV1] = Field(default_factory=list)
    parameters_schema: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)
    expected_outputs: list[ExpectedOutputV1] = Field(min_length=1)
    resources: ResourceRequestV1 = Field(default_factory=ResourceRequestV1)
    environment_id: str = Field(min_length=1)
    created_at: datetime
    created_by: str = Field(min_length=1)
    provenance: ProvenanceLinkV1

    @model_validator(mode="after")
    def prohibit_command_smuggling(self) -> "JobSpecV1":
        prohibited = {"command", "cmd", "shell", "argv", "script", "executable"}

        def keys(value: Any):
            if isinstance(value, dict):
                for key, item in value.items():
                    yield str(key).casefold()
                    yield from keys(item)
            elif isinstance(value, list):
                for item in value:
                    yield from keys(item)

        found = prohibited.intersection(keys(self.parameters))
        if found:
            raise ValueError(f"execution fields are prohibited in job parameters: {sorted(found)}")
        return self


class JobStatusV1(ContractModel):
    schema_version: str = "job_status.v1"
    job_spec_id: str = Field(min_length=1)
    backend_job_id: str | None = None
    state: JobState
    submitted_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    exit_code: int | None = None
    scheduler_message: str | None = None
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class ResultManifestV1(ContractModel):
    schema_version: str = "result_manifest.v1"
    result_id: str = Field(min_length=1)
    job_spec_id: str = Field(min_length=1)
    status: ResultStatus
    outputs: list[ArtifactRefV1] = Field(default_factory=list)
    output_contracts: dict[str, str] = Field(default_factory=dict)
    tool_versions: list[ToolIdentityV1] = Field(default_factory=list)
    checks_completed: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    completed_at: datetime
    provenance: ProvenanceLinkV1
