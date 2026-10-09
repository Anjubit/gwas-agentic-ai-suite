"""Harmonisation run manifest without implementing harmonisation."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from .base import ArtifactRefV1, ContractModel, ProvenanceLinkV1, ReferenceIdentityV1, ToolIdentityV1
from .build import BuildResolutionV1
from .enums import GenomeBuild, ResultStatus
from .sumstats import CanonicalSumstatsV1


class TransformationKind(StrEnum):
    ALLELE_SWAP = "ALLELE_SWAP"
    STRAND_COMPLEMENT = "STRAND_COMPLEMENT"
    SWAP_AND_COMPLEMENT = "SWAP_AND_COMPLEMENT"
    BETA_SIGN_FLIP = "BETA_SIGN_FLIP"
    ODDS_RATIO_INVERSION = "ODDS_RATIO_INVERSION"
    EAF_INVERSION = "EAF_INVERSION"
    LIFTOVER = "LIFTOVER"
    RSID_RECONCILIATION = "RSID_RECONCILIATION"


class TransformationSummaryV1(ContractModel):
    schema_version: str = "transformation_summary.v1"
    transformation: TransformationKind
    rows_considered: int = Field(ge=0)
    rows_changed: int = Field(ge=0)
    rows_failed: int = Field(ge=0)
    details_artifact: ArtifactRefV1 | None = None


class HarmonisationManifestV1(ContractModel):
    schema_version: str = "harmonisation_manifest.v1"
    harmonisation_id: str = Field(min_length=1)
    status: ResultStatus
    input_artifact: ArtifactRefV1
    build_resolution: BuildResolutionV1
    input_build: GenomeBuild
    output_build: GenomeBuild
    canonical_output: CanonicalSumstatsV1 | None = None
    analysis_ready_output: CanonicalSumstatsV1 | None = None
    rejected_output: ArtifactRefV1 | None = None
    review_output: ArtifactRefV1 | None = None
    transformations: list[TransformationSummaryV1] = Field(default_factory=list)
    references: list[ReferenceIdentityV1] = Field(default_factory=list)
    tool: ToolIdentityV1
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    # Run-level switches that change scientific behaviour (e.g. palindrome_eaf_rule).
    run_flags: dict[str, bool | int | float | str] = Field(default_factory=dict)
    provenance: ProvenanceLinkV1
