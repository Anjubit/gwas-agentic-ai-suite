"""Contracts for bounded action selection, observation, and human review."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field, model_validator

from .base import ArtifactRefV1, ContractModel, ProvenanceLinkV1, ToolIdentityV1
from .enums import AgentActionName


class ObservationStatus(StrEnum):
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    NEEDS_HUMAN_REVIEW = "NEEDS_HUMAN_REVIEW"


class HumanReviewReason(StrEnum):
    UNKNOWN_BUILD = "UNKNOWN_BUILD"
    AMBIGUOUS_BUILD = "AMBIGUOUS_BUILD"
    CONFLICTING_BUILD_EVIDENCE = "CONFLICTING_BUILD_EVIDENCE"
    INSUFFICIENT_BUILD_CONFIDENCE = "INSUFFICIENT_BUILD_CONFIDENCE"
    REFERENCE_MISMATCH = "REFERENCE_MISMATCH"
    INVALID_CANONICAL_SCHEMA = "INVALID_CANONICAL_SCHEMA"
    MISSING_REFERENCE_OR_ANCESTRY = "MISSING_REFERENCE_OR_ANCESTRY"
    REPEATED_TOOL_FAILURE = "REPEATED_TOOL_FAILURE"
    UNSUPPORTED_EVIDENCE_CLAIM = "UNSUPPORTED_EVIDENCE_CLAIM"
    POLICY_EXCEPTION = "POLICY_EXCEPTION"


class AgentActionV1(ContractModel):
    schema_version: str = "agent_action.v1"
    action_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    sequence: int = Field(ge=1)
    action: AgentActionName
    requested_by: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    input_contract: str = Field(min_length=1)
    input_artifact_ids: list[str] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)
    selected_at: datetime
    prompt_version: str | None = None

    @model_validator(mode="after")
    def prohibit_execution_payloads(self) -> "AgentActionV1":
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
            raise ValueError(f"execution fields are prohibited in agent parameters: {sorted(found)}")
        return self


class AgentObservationV1(ContractModel):
    schema_version: str = "agent_observation.v1"
    observation_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    action_id: str = Field(min_length=1)
    status: ObservationStatus
    tool: ToolIdentityV1 | None = None
    output_contract: str | None = None
    output_artifacts: list[ArtifactRefV1] = Field(default_factory=list)
    structured_result: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    retryable: bool = False
    started_at: datetime
    finished_at: datetime
    provenance: ProvenanceLinkV1


class ReviewOptionV1(ContractModel):
    option_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    consequence: str = Field(min_length=1)


class HumanReviewRequestV1(ContractModel):
    schema_version: str = "human_review_request.v1"
    review_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    reason: HumanReviewReason
    summary: str = Field(min_length=1)
    blocking: bool = True
    requested_action: AgentActionName | None = None
    supporting_artifacts: list[ArtifactRefV1] = Field(default_factory=list)
    options: list[ReviewOptionV1] = Field(min_length=1)
    requested_at: datetime
    requested_by: str = Field(min_length=1)
    provenance: ProvenanceLinkV1
