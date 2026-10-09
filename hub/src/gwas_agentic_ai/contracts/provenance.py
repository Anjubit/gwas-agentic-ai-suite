"""End-to-end provenance manifest contract."""

from __future__ import annotations

import json
from datetime import datetime

from pydantic import Field

from .agent import AgentActionV1, HumanReviewRequestV1
from .base import ArtifactRefV1, ContractModel, ReferenceIdentityV1, ToolIdentityV1


class GitRepositoryStateV1(ContractModel):
    schema_version: str = "git_repository_state.v1"
    repository: str = Field(min_length=1)
    commit: str = Field(min_length=1)
    branch: str | None = None
    dirty: bool
    status_summary: list[str] = Field(default_factory=list)


class MachineEnvironmentV1(ContractModel):
    schema_version: str = "machine_environment.v1"
    machine_id: str = Field(min_length=1)
    execution_backend: str = Field(min_length=1)
    operating_system: str = Field(min_length=1)
    os_version: str | None = None
    cpu_model: str = Field(min_length=1)
    cpu_count: int = Field(ge=1)
    ram_bytes: int = Field(ge=1)
    python_version: str = Field(min_length=1)


class ModelIdentityV1(ContractModel):
    schema_version: str = "model_identity.v1"
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    model_version: str | None = None
    endpoint_classification: str = Field(description="LOCAL or CLOUD")
    prompt_version: str = Field(min_length=1)
    parameters: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class HumanInterventionV1(ContractModel):
    intervention_id: str = Field(min_length=1)
    review_request: HumanReviewRequestV1
    decision: str = Field(min_length=1)
    decided_by: str = Field(min_length=1)
    decided_at: datetime
    rationale: str = Field(min_length=1)


class RunManifestV1(ContractModel):
    schema_version: str = "run_manifest.v1"
    run_id: str = Field(min_length=1)
    created_at: datetime
    completed_at: datetime | None = None
    git_repositories: list[GitRepositoryStateV1] = Field(min_length=1)
    inputs: list[ArtifactRefV1] = Field(min_length=1)
    config_artifact: ArtifactRefV1
    references: list[ReferenceIdentityV1] = Field(default_factory=list)
    machine: MachineEnvironmentV1
    tools: list[ToolIdentityV1] = Field(default_factory=list)
    models: list[ModelIdentityV1] = Field(default_factory=list)
    actions: list[AgentActionV1] = Field(default_factory=list)
    artifacts: list[ArtifactRefV1] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    human_interventions: list[HumanInterventionV1] = Field(default_factory=list)


class OllamaPlacementV1(ContractModel):
    """One model loaded in the Ollama daemon, as reported by `/api/ps` at finalisation."""

    schema_version: str = "ollama_placement.v1"
    name: str = Field(min_length=1)
    digest: str | None = None
    size_bytes: int | None = Field(default=None, ge=0)
    size_vram_bytes: int | None = Field(default=None, ge=0)
    context_length: int | None = Field(default=None, ge=1)
    expires_at: str | None = None


class MachineEnvironmentV2(ContractModel):
    """Machine identity for a run. Values that could not be read are None and listed in `unavailable_fields`.

    V1 recorded `platform.processor()` as the CPU (``"arm"`` on Apple silicon) and the Darwin kernel release as the
    OS version. V2 records the hardware model, chip, OS product version and build, and the kernel separately.
    """

    schema_version: str = "machine_environment.v2"
    machine_id_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    machine_id_source: str = Field(min_length=1, description="what was hashed, e.g. IOPlatformUUID or hostname")
    execution_backend: str = Field(min_length=1)
    hardware_model: str | None = None
    chip: str | None = None
    cpu_architecture: str = Field(min_length=1)
    cpu_cores_physical: int | None = Field(default=None, ge=1)
    cpu_cores_logical: int | None = Field(default=None, ge=1)
    cpu_cores_performance: int | None = Field(default=None, ge=1)
    cpu_cores_efficiency: int | None = Field(default=None, ge=1)
    ram_bytes: int | None = Field(default=None, ge=1)
    os_name: str = Field(min_length=1)
    os_version: str | None = None
    os_build: str | None = None
    kernel: str = Field(min_length=1)
    python_version: str = Field(min_length=1)
    python_implementation: str = Field(min_length=1)
    ollama_server_version: str | None = None
    ollama_placement: list[OllamaPlacementV1] = Field(default_factory=list)
    unavailable_fields: list[str] = Field(default_factory=list)


class RunManifestV2(ContractModel):
    """As `RunManifestV1`, with `MachineEnvironmentV2`. New runs write V2; V1 manifests remain readable."""

    schema_version: str = "run_manifest.v2"
    run_id: str = Field(min_length=1)
    created_at: datetime
    completed_at: datetime | None = None
    git_repositories: list[GitRepositoryStateV1] = Field(min_length=1)
    inputs: list[ArtifactRefV1] = Field(min_length=1)
    config_artifact: ArtifactRefV1
    references: list[ReferenceIdentityV1] = Field(default_factory=list)
    machine: MachineEnvironmentV2
    tools: list[ToolIdentityV1] = Field(default_factory=list)
    models: list[ModelIdentityV1] = Field(default_factory=list)
    actions: list[AgentActionV1] = Field(default_factory=list)
    artifacts: list[ArtifactRefV1] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    human_interventions: list[HumanInterventionV1] = Field(default_factory=list)


class UnknownRunManifestVersionError(ValueError):
    """A run manifest declares a schema version this reader does not know (never coerced)."""


RUN_MANIFEST_VERSIONS: dict[str, type[RunManifestV1] | type[RunManifestV2]] = {
    "run_manifest.v1": RunManifestV1,
    "run_manifest.v2": RunManifestV2,
}


def parse_run_manifest(text: str) -> RunManifestV1 | RunManifestV2:
    """Validate a run manifest against the contract its `schema_version` names."""
    data = json.loads(text)
    version = data.get("schema_version") if isinstance(data, dict) else None
    model = RUN_MANIFEST_VERSIONS.get(version) if isinstance(version, str) else None
    if model is None:
        raise UnknownRunManifestVersionError(f"unknown run manifest schema_version: {version!r}")
    return model.model_validate(data)
