"""Stable port for the authoritative deterministic post-GWAS package."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from pydantic import Field, model_validator

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ContractModel, ReferenceIdentityV1
from gwas_agentic_ai.contracts.build import BuildResolutionV1
from gwas_agentic_ai.contracts.execution import ResultManifestV1
from gwas_agentic_ai.contracts.harmonisation import HarmonisationManifestV1
from gwas_agentic_ai.contracts.postgwas import PostGWASResultV1


class PostGWASRequestV1(ContractModel):
    """Fully governed handoff from harmonisation to deterministic post-GWAS."""

    schema_version: str = "post_gwas_request.v1"
    run_id: str = Field(min_length=1)
    analysis_id: str = Field(min_length=1)
    analysis_ready_artifact_path: Path
    harmonisation_manifest: HarmonisationManifestV1
    harmonisation_manifest_artifact: ArtifactRefV1
    build_resolution: BuildResolutionV1
    build_resolution_artifact: ArtifactRefV1
    configuration: dict[str, Any]
    references: list[ReferenceIdentityV1] = Field(min_length=1)
    output_dir: Path

    @model_validator(mode="after")
    def output_must_not_overlap_inputs(self) -> "PostGWASRequestV1":
        output = self.output_dir.resolve()
        full = self.harmonisation_manifest.canonical_output
        protected = {
            self.analysis_ready_artifact_path.resolve().parent,
            _file_uri_path(self.harmonisation_manifest_artifact.uri).parent,
            _file_uri_path(self.build_resolution_artifact.uri).parent,
        }
        if full is not None:
            protected.add(_file_uri_path(full.data_artifact.uri).parent)
        if output in protected:
            raise ValueError("output_dir must not be an input or contract-artifact directory")
        return self


def _file_uri_path(uri: str) -> Path:
    from urllib.parse import unquote, urlparse

    parsed = urlparse(uri)
    if parsed.scheme != "file":
        raise ValueError("governing contract artifacts must use file URIs")
    return Path(unquote(parsed.path)).resolve()


@dataclass(frozen=True)
class PostGWASExecutionV1:
    result: PostGWASResultV1
    result_manifest: ResultManifestV1
    integration_manifest_path: Path


class PostGWASPort(Protocol):
    def run(self, request: PostGWASRequestV1) -> PostGWASExecutionV1:
        """Execute the approved deterministic package and return governed contracts."""
