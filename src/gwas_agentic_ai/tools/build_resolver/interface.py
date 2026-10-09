"""Stable build-resolution port independent of the authoritative implementation."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pydantic import Field, model_validator

from gwas_agentic_ai.contracts.base import ContractModel, ReferenceIdentityV1
from gwas_agentic_ai.contracts.build import BuildConfidence, BuildResolutionV1
from gwas_agentic_ai.contracts.enums import GenomeBuild


class BuildResolverOptionsV1(ContractModel):
    """Resolver parameters. Reference coordinate validation/inference is on by default (DL-001)."""

    schema_version: str = "build_resolver_options.v1"
    infer_coordinates: bool = True
    validate_coordinates: bool = True
    sample_size: int = Field(default=10_000, ge=1)
    # Seeded random variant sample (gwas-build-agent >= 1.2.0), recorded in diagnostics.sampling.
    sample_seed: int = Field(default=42, ge=0)
    # Inference cache keyed by input/reference checksums; None defers to $GWAS_BUILD_AGENT_CACHE_DIR.
    cache_dir: Path | None = None
    min_evaluable: int = Field(default=1_000, ge=1)
    min_match_rate: float = Field(default=0.70, ge=0, le=1)
    min_match_rate_difference: float = Field(default=0.10, ge=0, le=1)


class BuildGatePolicyV1(ContractModel):
    """Explicit operational policy; it is not a claim of scientific calibration."""

    schema_version: str = "build_gate_policy.v1"
    policy_id: str = Field(min_length=1)
    proceed_confidences: frozenset[BuildConfidence] = Field(min_length=1)
    supported_builds: frozenset[GenomeBuild] = Field(
        default_factory=lambda: frozenset({GenomeBuild.GRCH37, GenomeBuild.GRCH38})
    )

    @model_validator(mode="after")
    def policy_cannot_authorize_not_applicable(self) -> "BuildGatePolicyV1":
        if BuildConfidence.NOT_APPLICABLE in self.proceed_confidences:
            raise ValueError("NOT_APPLICABLE confidence can never authorize processing")
        if BuildConfidence.LOW in self.proceed_confidences:
            raise ValueError("LOW confidence can never authorize processing; it always requires human review")
        if GenomeBuild.GRCH36 in self.supported_builds:
            raise ValueError("GRCh36 is not a supported resolved target")
        return self


class BuildReferenceInputV1(ContractModel):
    schema_version: str = "build_reference_input.v1"
    genome_build: GenomeBuild
    path: Path
    identity: ReferenceIdentityV1
    verify_checksum: bool = False

    @model_validator(mode="after")
    def require_matching_supported_identity(self) -> "BuildReferenceInputV1":
        if self.genome_build == GenomeBuild.GRCH36:
            raise ValueError("the authoritative resolver accepts only GRCh37/GRCh38 references")
        if self.identity.genome_build != self.genome_build.value:
            raise ValueError("reference identity genome_build does not match reference input")
        return self


class BuildResolverRequestV1(ContractModel):
    schema_version: str = "build_resolver_request.v1"
    run_id: str = Field(min_length=1)
    resolution_id: str = Field(min_length=1)
    summary_path: Path
    metadata_path: Path | None = None
    grch37_reference: BuildReferenceInputV1 | None = None
    grch38_reference: BuildReferenceInputV1 | None = None
    options: BuildResolverOptionsV1 = Field(default_factory=BuildResolverOptionsV1)
    gate_policy: BuildGatePolicyV1

    @model_validator(mode="after")
    def coordinate_evidence_requires_both_references(self) -> "BuildResolverRequestV1":
        uses_coordinates = self.options.validate_coordinates or self.options.infer_coordinates
        if uses_coordinates and (self.grch37_reference is None or self.grch38_reference is None):
            raise ValueError(
                "coordinate validation/inference requires both GRCh37 and GRCh38 references; "
                "load them with load_build_references(), or opt out explicitly with "
                "validate_coordinates=False and infer_coordinates=False (label-only results are "
                "LOW confidence and require review)"
            )
        return self


class BuildResolverPort(Protocol):
    """The only build-resolver interface used outside the adapter package."""

    def resolve(self, request: BuildResolverRequestV1) -> BuildResolutionV1:
        """Resolve one immutable input into a versioned build contract."""
