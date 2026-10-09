"""Genome-build resolution contract and mandatory processing gate."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import Field, model_validator

from .base import ArtifactRefV1, ContractModel, ProvenanceLinkV1, ReferenceIdentityV1
from .enums import GateDecision, GenomeBuild


class BuildResolutionStatus(StrEnum):
    RESOLVED = "RESOLVED"
    UNKNOWN = "UNKNOWN"
    AMBIGUOUS = "AMBIGUOUS"
    CONFLICT = "CONFLICT"
    UNSUPPORTED = "UNSUPPORTED"
    ERROR = "ERROR"


class BuildConfidence(StrEnum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class BuildEvidenceV1(ContractModel):
    schema_version: str = "build_evidence.v1"
    source: str = Field(min_length=1)
    field: str | None = None
    observed_value: str | None = None
    normalized_build: GenomeBuild | None = None
    strength: str = Field(min_length=1)
    details: dict[str, Any] = Field(default_factory=dict)


class BuildResolutionV1(ContractModel):
    """Versioned resolver output; unresolved states can never authorize processing."""

    schema_version: str = "build_resolution.v1"
    resolution_id: str = Field(min_length=1)
    input_artifact: ArtifactRefV1
    status: BuildResolutionStatus
    genome_build: GenomeBuild | None = None
    confidence: BuildConfidence
    method: str = Field(min_length=1)
    evidence: list[BuildEvidenceV1] = Field(default_factory=list)
    references: list[ReferenceIdentityV1] = Field(default_factory=list)
    gate_decision: GateDecision
    warnings: list[str] = Field(default_factory=list)
    diagnostics: dict[str, Any] = Field(default_factory=dict)
    provenance: ProvenanceLinkV1

    @model_validator(mode="after")
    def enforce_resolution_gate(self) -> "BuildResolutionV1":
        if self.status == BuildResolutionStatus.RESOLVED and self.genome_build is None:
            raise ValueError("RESOLVED requires an explicit genome_build")
        if self.status != BuildResolutionStatus.RESOLVED and self.genome_build is not None:
            raise ValueError("unresolved status must not assert a genome_build")
        if self.status in {
            BuildResolutionStatus.UNKNOWN,
            BuildResolutionStatus.AMBIGUOUS,
            BuildResolutionStatus.CONFLICT,
            BuildResolutionStatus.UNSUPPORTED,
            BuildResolutionStatus.ERROR,
        } and self.gate_decision == GateDecision.PROCEED:
            raise ValueError("unresolved, conflicting, unsupported, or failed build cannot proceed")
        if self.genome_build == GenomeBuild.GRCH36 and self.gate_decision == GateDecision.PROCEED:
            raise ValueError("GRCh36 is explicitly modelled but unsupported by current processing")
        return self
