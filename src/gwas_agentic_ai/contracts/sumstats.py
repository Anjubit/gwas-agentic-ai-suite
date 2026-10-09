"""Canonical summary-statistics record and artifact contracts."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field, model_validator

from .base import ArtifactRefV1, ContractModel, ProvenanceLinkV1
from .enums import EffectMeasure, GenomeBuild, HarmonisationStatus


class CanonicalArtifactRole(StrEnum):
    """Scientific role of a canonical summary-statistics artifact."""

    FULL_HARMONISATION = "FULL_HARMONISATION"
    ANALYSIS_READY = "ANALYSIS_READY"


class AnalysisReadyLineageV1(ContractModel):
    """Reproducible filtering lineage from the full governed artifact."""

    schema_version: str = "analysis_ready_lineage.v1"
    parent_full_artifact: ArtifactRefV1
    filtering_policy_id: str = Field(min_length=1)
    filtering_policy_version: str = Field(min_length=1)
    input_row_count: int = Field(ge=0)
    analysis_ready_row_count: int = Field(ge=0)
    excluded_row_count: int = Field(ge=0)
    review_row_count: int = Field(ge=0)

    @model_validator(mode="after")
    def counts_must_reconcile(self) -> "AnalysisReadyLineageV1":
        if (
            self.analysis_ready_row_count
            + self.excluded_row_count
            + self.review_row_count
            != self.input_row_count
        ):
            raise ValueError("analysis-ready lineage row counts must reconcile to input_row_count")
        return self


class CanonicalSumstatsRecordV1(ContractModel):
    """One canonical row; effect alleles are never inferred to be genomic REF/ALT."""

    schema_version: str = "canonical_sumstats_record.v1"
    row_id: str = Field(min_length=1)
    variant_id: str | None = None
    rsid: str | None = Field(default=None, pattern=r"^rs[0-9]+$")
    chromosome: str = Field(pattern=r"^(?:[1-9]|1[0-9]|2[0-2]|X|Y|MT)$")
    position: int = Field(ge=1)
    effect_allele: str | None = Field(default=None, min_length=1)
    other_allele: str | None = Field(default=None, min_length=1)
    reference_allele: str | None = Field(default=None, min_length=1)
    alternate_allele: str | None = Field(default=None, min_length=1)
    beta: float | None = None
    standard_error: float | None = Field(default=None, gt=0)
    odds_ratio: float | None = Field(default=None, gt=0)
    effect_allele_frequency: float | None = Field(default=None, ge=0, le=1)
    p_value: float | None = Field(default=None, ge=0, le=1)
    sample_size: float | None = Field(default=None, gt=0)
    genome_build: GenomeBuild
    harmonisation_status: HarmonisationStatus
    exclusion_reason: str | None = None
    source_row: int = Field(ge=1)
    source_file: str = Field(min_length=1)

    @model_validator(mode="after")
    def enforce_pair_and_status_invariants(self) -> "CanonicalSumstatsRecordV1":
        if (self.effect_allele is None) != (self.other_allele is None):
            raise ValueError("effect_allele and other_allele must be supplied together")
        if (self.reference_allele is None) != (self.alternate_allele is None):
            raise ValueError("reference_allele and alternate_allele must be supplied together")
        if self.effect_allele and self.effect_allele == self.other_allele:
            raise ValueError("effect_allele and other_allele must differ")
        if self.reference_allele and self.reference_allele == self.alternate_allele:
            raise ValueError("reference_allele and alternate_allele must differ")
        if self.harmonisation_status == HarmonisationStatus.EXCLUDED and not self.exclusion_reason:
            raise ValueError("EXCLUDED rows require exclusion_reason")
        if self.harmonisation_status != HarmonisationStatus.EXCLUDED and self.exclusion_reason:
            raise ValueError("exclusion_reason is valid only for EXCLUDED rows")
        return self


class CanonicalSumstatsV1(ContractModel):
    """Dataset-level contract; the large table remains an immutable artifact."""

    schema_version: str = "canonical_sumstats.v1"
    dataset_id: str = Field(min_length=1)
    artifact_role: CanonicalArtifactRole = CanonicalArtifactRole.FULL_HARMONISATION
    data_artifact: ArtifactRefV1
    record_schema_version: str = "canonical_sumstats_record.v1"
    format: str = Field(pattern=r"^(tsv|tsv.gz|parquet)$")
    row_count: int = Field(ge=0)
    columns: list[str] = Field(min_length=1)
    genome_build: GenomeBuild
    effect_measure: EffectMeasure
    source_artifacts: list[ArtifactRefV1] = Field(min_length=1)
    included_rows: int = Field(ge=0)
    excluded_rows: int = Field(ge=0)
    review_rows: int = Field(ge=0)
    analysis_ready_lineage: AnalysisReadyLineageV1 | None = None
    provenance: ProvenanceLinkV1

    @model_validator(mode="after")
    def counts_must_balance(self) -> "CanonicalSumstatsV1":
        if self.included_rows + self.excluded_rows + self.review_rows != self.row_count:
            raise ValueError("included, excluded, and review counts must equal row_count")
        if self.artifact_role == CanonicalArtifactRole.FULL_HARMONISATION:
            if self.analysis_ready_lineage is not None:
                raise ValueError("full harmonisation artifacts cannot declare analysis-ready lineage")
            return self
        if self.analysis_ready_lineage is None:
            raise ValueError("analysis-ready artifacts require parent and filtering lineage")
        if self.excluded_rows or self.review_rows or self.included_rows != self.row_count:
            raise ValueError("analysis-ready artifacts may contain only included rows")
        if self.analysis_ready_lineage.analysis_ready_row_count != self.row_count:
            raise ValueError("analysis-ready row_count must match lineage analysis_ready_row_count")
        parent = self.analysis_ready_lineage.parent_full_artifact
        if not any(
            item.artifact_id == parent.artifact_id and item.sha256 == parent.sha256
            for item in self.source_artifacts
        ):
            raise ValueError("analysis-ready parent artifact must be present in source_artifacts")
        return self
