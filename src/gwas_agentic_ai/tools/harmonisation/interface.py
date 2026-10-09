"""Stable port for the deterministic harmonisation implementation."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pydantic import Field, model_validator

from gwas_agentic_ai.contracts.base import ContractModel, ReferenceIdentityV1
from gwas_agentic_ai.contracts.build import BuildResolutionV1
from gwas_agentic_ai.contracts.harmonisation import HarmonisationManifestV1


class HarmonisationRequestV1(ContractModel):
    schema_version: str = "harmonisation_request.v1"
    run_id: str = Field(min_length=1)
    harmonisation_id: str = Field(min_length=1)
    input_path: Path
    build_resolution: BuildResolutionV1
    mapping_path: Path
    study_config_path: Path
    qc_profile_path: Path
    reference_bundle_path: Path
    references: list[ReferenceIdentityV1] = Field(min_length=1)
    output_dir: Path
    output_prefix: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    # Optional palindrome EAF strand rule (audit M2). Off by default; when on, the bundle's
    # 1000G AF VCF and index must be in the checksummed reference registry.
    palindrome_eaf_rule: bool = False

    @model_validator(mode="after")
    def output_must_not_overlap_input(self) -> "HarmonisationRequestV1":
        if self.output_dir.resolve() == self.input_path.resolve().parent:
            raise ValueError("output_dir must not be the input artifact directory")
        return self


class HarmonisationPort(Protocol):
    def harmonise(self, request: HarmonisationRequestV1) -> HarmonisationManifestV1:
        """Run the approved deterministic implementation and return its manifest."""
