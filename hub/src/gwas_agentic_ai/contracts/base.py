"""Shared primitives for versioned, artifact-backed contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ContractModel(BaseModel):
    """Strict base model used by all externally persisted contracts."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        str_strip_whitespace=True,
    )

    @model_validator(mode="after")
    def enforce_declared_schema_version(self) -> "ContractModel":
        field = type(self).model_fields.get("schema_version")
        if field is not None and field.default is not None:
            if getattr(self, "schema_version") != field.default:
                raise ValueError(f"schema_version must be {field.default!r}")
        return self


class ArtifactRefV1(ContractModel):
    """Immutable identity for an input, output, or reference artifact."""

    schema_version: str = "artifact_ref.v1"
    artifact_id: str = Field(min_length=1)
    role: str = Field(min_length=1)
    uri: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int | None = Field(default=None, ge=0)
    media_type: str | None = None
    created_at: datetime | None = None
    producer: str | None = None


class ToolIdentityV1(ContractModel):
    schema_version: str = "tool_identity.v1"
    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    repository: str | None = None
    git_commit: str | None = None
    container_digest: str | None = None


class ReferenceIdentityV1(ContractModel):
    schema_version: str = "reference_identity.v1"
    reference_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    genome_build: str | None = None
    source_uri: str | None = None
    artifacts: list[ArtifactRefV1] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProvenanceLinkV1(ContractModel):
    """Minimal link back to the run and action that produced an object."""

    schema_version: str = "provenance_link.v1"
    run_id: str = Field(min_length=1)
    action_id: str | None = None
    tool: ToolIdentityV1 | None = None
    input_artifact_ids: list[str] = Field(default_factory=list)
    reference_ids: list[str] = Field(default_factory=list)
    recorded_at: datetime
