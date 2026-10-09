"""Contract for deterministic post-GWAS outputs."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field, model_validator

from .base import ArtifactRefV1, ContractModel, ProvenanceLinkV1, ReferenceIdentityV1, ToolIdentityV1
from .enums import GenomeBuild, ResultStatus


class PostGWASOperation(StrEnum):
    PLINK_CLUMPING = "PLINK_CLUMPING"
    LOCUS_CONSTRUCTION = "LOCUS_CONSTRUCTION"
    VEP_ANNOTATION = "VEP_ANNOTATION"
    POSITIONAL_GENE_MAPPING = "POSITIONAL_GENE_MAPPING"
    DETERMINISTIC_GENE_RANKING = "DETERMINISTIC_GENE_RANKING"


class PostGWASResultV1(ContractModel):
    schema_version: str = "post_gwas_result.v1"
    analysis_id: str = Field(min_length=1)
    status: ResultStatus
    canonical_input: ArtifactRefV1
    genome_build: GenomeBuild
    ancestry: str | None = None
    operations_requested: list[PostGWASOperation] = Field(min_length=1)
    operations_completed: list[PostGWASOperation] = Field(default_factory=list)
    ld_reference_panel: ReferenceIdentityV1 | None = None
    annotation_references: list[ReferenceIdentityV1] = Field(default_factory=list)
    loci_artifact: ArtifactRefV1 | None = None
    variant_annotations_artifact: ArtifactRefV1 | None = None
    gene_evidence_artifact: ArtifactRefV1 | None = None
    gene_ranking_artifact: ArtifactRefV1 | None = None
    tools: list[ToolIdentityV1] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    provenance: ProvenanceLinkV1

    @model_validator(mode="after")
    def clumping_requires_declared_panel(self) -> "PostGWASResultV1":
        if PostGWASOperation.PLINK_CLUMPING in self.operations_requested:
            if not self.ancestry or self.ld_reference_panel is None:
                raise ValueError("PLINK clumping requires ancestry and an LD reference panel")
        return self
