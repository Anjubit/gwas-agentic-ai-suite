"""Evidence contracts that separate retrieval, citation identity, and entailment."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import Field, model_validator

from .base import ArtifactRefV1, ContractModel, ProvenanceLinkV1, ToolIdentityV1
from .enums import ResultStatus
from .postgwas import PostGWASResultV1


class EvidenceSource(StrEnum):
    PUBMED = "PUBMED"
    PUBMED_CENTRAL = "PUBMED_CENTRAL"
    EUROPE_PMC = "EUROPE_PMC"
    GWAS_CATALOG = "GWAS_CATALOG"
    OTHER_CURATED = "OTHER_CURATED"


class CitationValidation(StrEnum):
    VALID = "VALID"
    INVALID = "INVALID"
    NOT_CHECKED = "NOT_CHECKED"


class ClaimSupport(StrEnum):
    SUPPORTED = "SUPPORTED"
    PARTIALLY_SUPPORTED = "PARTIALLY_SUPPORTED"
    UNSUPPORTED = "UNSUPPORTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    NOT_ASSESSED = "NOT_ASSESSED"


class EvidenceItemV1(ContractModel):
    schema_version: str = "evidence_item.v1"
    evidence_id: str = Field(min_length=1)
    source: EvidenceSource
    source_identifier: str = Field(min_length=1)
    title: str = Field(min_length=1)
    authors: list[str] = Field(default_factory=list)
    publication_year: int | None = Field(default=None, ge=1800)
    doi: str | None = None
    url: str | None = None
    query: str = Field(min_length=1)
    retrieved_at: datetime
    access_scope: str = Field(description="ABSTRACT, FULL_TEXT, METADATA, or another explicit scope")
    supporting_text: str | None = None
    content_artifact: ArtifactRefV1 | None = None
    citation_validation: CitationValidation = CitationValidation.NOT_CHECKED
    limitations: list[str] = Field(default_factory=list)


class ClaimEvidenceLinkV1(ContractModel):
    schema_version: str = "claim_evidence_link.v1"
    claim_id: str = Field(min_length=1)
    claim_text: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    support_status: ClaimSupport
    supporting_spans: dict[str, list[str]] = Field(default_factory=dict)
    evaluator: ToolIdentityV1 | None = None
    rationale: str | None = None

    @model_validator(mode="after")
    def supported_claims_need_evidence(self) -> "ClaimEvidenceLinkV1":
        if self.support_status in {ClaimSupport.SUPPORTED, ClaimSupport.PARTIALLY_SUPPORTED}:
            if not self.evidence_ids:
                raise ValueError("supported claims require at least one evidence_id")
        return self


class EvidenceBundleV1(ContractModel):
    schema_version: str = "evidence_bundle.v1"
    bundle_id: str = Field(min_length=1)
    research_question: str = Field(min_length=1)
    retrieval_queries: list[str] = Field(min_length=1)
    evidence_items: list[EvidenceItemV1] = Field(default_factory=list)
    claim_links: list[ClaimEvidenceLinkV1] = Field(default_factory=list)
    retrieval_tools: list[ToolIdentityV1] = Field(default_factory=list)
    prompt_version: str | None = None
    warnings: list[str] = Field(default_factory=list)
    provenance: ProvenanceLinkV1

# ---------------------------------------------------------------------------
# Phase 2D governed evidence boundary. The V1 classes above are frozen; the
# breaking evidence item/claim/bundle changes are V2 classes, not V1 edits.
# ---------------------------------------------------------------------------


class EvidenceTargetType(StrEnum):
    VARIANT = "VARIANT"
    LOCUS = "LOCUS"
    GENE = "GENE"
    PHENOTYPE = "PHENOTYPE"


class EvidenceAccessScope(StrEnum):
    TITLE_ONLY = "TITLE_ONLY"
    ABSTRACT = "ABSTRACT"
    FULL_TEXT = "FULL_TEXT"
    PREPRINT = "PREPRINT"
    METADATA = "METADATA"


class PeerReviewStatus(StrEnum):
    PEER_REVIEWED = "PEER_REVIEWED"
    PREPRINT = "PREPRINT"
    NOT_DETERMINED = "NOT_DETERMINED"


class QueryExpansionMethod(StrEnum):
    NONE = "NONE"
    DETERMINISTIC_RULES = "DETERMINISTIC_RULES"
    LLM = "LLM"


class CacheStatus(StrEnum):
    DISABLED = "DISABLED"
    HIT = "HIT"
    MISS_STORED = "MISS_STORED"


class LLMProcessingLocation(StrEnum):
    NOT_USED = "NOT_USED"
    LOCAL = "LOCAL"
    EXTERNAL_CLOUD = "EXTERNAL_CLOUD"


class CitationIdentityStatus(StrEnum):
    """Citation identity relative to the retrieved corpus; never semantic support."""

    CITATION_RETRIEVED = "CITATION_RETRIEVED"
    CITATION_SOURCE_AVAILABLE = "CITATION_SOURCE_AVAILABLE"
    CITATION_NOT_IN_CORPUS = "CITATION_NOT_IN_CORPUS"
    NOT_CHECKED = "NOT_CHECKED"


class ClaimValidationLevel(StrEnum):
    CLAIM_HAS_EVIDENCE_SPAN = "CLAIM_HAS_EVIDENCE_SPAN"
    CLAIM_SUPPORT_VALIDATED = "CLAIM_SUPPORT_VALIDATED"
    CLAIM_SUPPORT_UNCERTAIN = "CLAIM_SUPPORT_UNCERTAIN"
    CLAIM_UNSUPPORTED = "CLAIM_UNSUPPORTED"
    NOT_ASSESSED = "NOT_ASSESSED"


class EvidenceTargetV1(ContractModel):
    schema_version: str = "evidence_target.v1"
    target_id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    target_type: EvidenceTargetType
    target_identifier: str = Field(min_length=1)
    phenotype: str | None = None
    analysis_context: str | None = None
    original_query: str = Field(min_length=1)
    source_artifact: ArtifactRefV1 | None = None
    source_field: str | None = None

    @model_validator(mode="after")
    def scientific_targets_require_postgwas_lineage(self) -> "EvidenceTargetV1":
        if self.target_type != EvidenceTargetType.PHENOTYPE:
            if self.source_artifact is None or not self.source_field:
                raise ValueError("variant, locus, and gene targets require a source artifact and field")
        return self


class EvidenceQueryPolicyV1(ContractModel):
    schema_version: str = "evidence_query_policy.v1"
    policy_id: str = Field(min_length=1)
    policy_version: str = Field(min_length=1)
    max_results_per_source: int = Field(ge=1, le=1000)
    expansion_method: QueryExpansionMethod = QueryExpansionMethod.NONE
    filters: dict[str, str | int | float | bool] = Field(default_factory=dict)
    cache_enabled: bool = False


class EvidenceRequestV1(ContractModel):
    schema_version: str = "evidence_request.v1"
    request_id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    originating_analysis_id: str = Field(min_length=1)
    postgwas_result: PostGWASResultV1
    postgwas_result_artifact: ArtifactRefV1
    targets: list[EvidenceTargetV1] = Field(min_length=1)
    requested_sources: list[EvidenceSource] = Field(min_length=1)
    query_policy: EvidenceQueryPolicyV1
    provenance: ProvenanceLinkV1

    @model_validator(mode="after")
    def bind_request_to_postgwas(self) -> "EvidenceRequestV1":
        if self.postgwas_result.status != ResultStatus.SUCCEEDED:
            raise ValueError("evidence retrieval requires a successful PostGWASResultV1")
        if self.originating_analysis_id != self.postgwas_result.analysis_id:
            raise ValueError("originating analysis ID differs from PostGWASResultV1")
        if len({target.target_id for target in self.targets}) != len(self.targets):
            raise ValueError("evidence target IDs must be unique")
        if len(set(self.requested_sources)) != len(self.requested_sources):
            raise ValueError("requested evidence sources must be unique")
        return self


class EvidenceQueryV1(ContractModel):
    schema_version: str = "evidence_query.v1"
    query_id: str = Field(min_length=1)
    target_id: str = Field(min_length=1)
    source: EvidenceSource
    original_query: str = Field(min_length=1)
    executed_query: str = Field(min_length=1)
    expanded_queries: list[str] = Field(default_factory=list)
    expansion_method: QueryExpansionMethod
    expansion_provider: str | None = None
    expansion_model: str | None = None
    searched_at: datetime
    result_identifiers: list[str] = Field(default_factory=list)
    retrieval_limit: int = Field(ge=1)
    filters: dict[str, str | int | float | bool] = Field(default_factory=dict)
    cache_status: CacheStatus = CacheStatus.DISABLED
    error: str | None = None

    @model_validator(mode="after")
    def llm_expansion_is_visible(self) -> "EvidenceQueryV1":
        if self.expansion_method == QueryExpansionMethod.LLM:
            if not self.expansion_provider or not self.expansion_model:
                raise ValueError("LLM query expansion requires provider and model")
        if len(set(self.result_identifiers)) != len(self.result_identifiers):
            raise ValueError("query result identifiers must be unique")
        return self


class EvidenceItemV2(ContractModel):
    schema_version: str = "evidence_item.v2"
    evidence_id: str = Field(min_length=1)
    source: EvidenceSource
    sources: list[EvidenceSource] = Field(min_length=1)
    source_identifier: str = Field(min_length=1)
    pmid: str | None = Field(default=None, pattern=r"^[0-9]+$")
    pmcid: str | None = Field(default=None, pattern=r"^PMC[0-9]+$")
    doi: str | None = None
    title: str = Field(min_length=1)
    authors: list[str] = Field(default_factory=list)
    journal: str | None = None
    publication_date: str | None = None
    publication_year: int | None = Field(default=None, ge=1800)
    abstract: str | None = None
    evidence_text: str | None = None
    url: str | None = None
    retrieval_query_ids: list[str] = Field(min_length=1)
    query: str = Field(min_length=1)
    retrieved_at: datetime
    access_scope: EvidenceAccessScope
    access_status: str | None = None
    peer_review_status: PeerReviewStatus = PeerReviewStatus.NOT_DETERMINED
    content_artifact: ArtifactRefV1 | None = None
    citation_validation: CitationIdentityStatus = CitationIdentityStatus.NOT_CHECKED
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def content_scope_matches_available_text(self) -> "EvidenceItemV2":
        if self.source not in self.sources:
            raise ValueError("primary evidence source must occur in sources")
        if len(set(self.sources)) != len(self.sources):
            raise ValueError("evidence sources must be unique")
        if len(set(self.retrieval_query_ids)) != len(self.retrieval_query_ids):
            raise ValueError("retrieval query IDs must be unique")
        if self.access_scope == EvidenceAccessScope.ABSTRACT and not self.abstract:
            raise ValueError("ABSTRACT evidence requires abstract text")
        if self.access_scope == EvidenceAccessScope.FULL_TEXT and not (
            self.evidence_text or self.content_artifact
        ):
            raise ValueError("FULL_TEXT evidence requires text or a content artifact")
        if self.access_scope == EvidenceAccessScope.PREPRINT:
            if self.peer_review_status != PeerReviewStatus.PREPRINT:
                raise ValueError("PREPRINT evidence requires PREPRINT review status")
        return self


class ClaimEvidenceLinkV2(ContractModel):
    schema_version: str = "claim_evidence_link.v2"
    claim_id: str = Field(min_length=1)
    claim_text: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    citation_status: CitationIdentityStatus = CitationIdentityStatus.NOT_CHECKED
    support_status: ClaimSupport
    validation_level: ClaimValidationLevel = ClaimValidationLevel.NOT_ASSESSED
    supporting_spans: dict[str, list[str]] = Field(default_factory=dict)
    evaluator: ToolIdentityV1 | None = None
    rationale: str | None = None

    @model_validator(mode="after")
    def validate_support_claim(self) -> "ClaimEvidenceLinkV2":
        if self.support_status in {ClaimSupport.SUPPORTED, ClaimSupport.PARTIALLY_SUPPORTED}:
            if not self.evidence_ids:
                raise ValueError("supported claims require at least one evidence_id")
        if self.validation_level in {
            ClaimValidationLevel.CLAIM_HAS_EVIDENCE_SPAN,
            ClaimValidationLevel.CLAIM_SUPPORT_VALIDATED,
        } and not self.supporting_spans:
            raise ValueError("span/validated claims require supporting spans")
        if self.validation_level == ClaimValidationLevel.CLAIM_SUPPORT_VALIDATED:
            if self.evaluator is None:
                raise ValueError("validated claim support requires an evaluator identity")
        if self.validation_level == ClaimValidationLevel.CLAIM_UNSUPPORTED:
            if self.support_status != ClaimSupport.UNSUPPORTED:
                raise ValueError("CLAIM_UNSUPPORTED requires UNSUPPORTED support status")
        return self


class EvidenceBundleV2(ContractModel):
    schema_version: str = "evidence_bundle.v2"
    bundle_id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    bundle_artifact_id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
    research_question: str = Field(min_length=1)
    evidence_request: EvidenceRequestV1
    retrieval_queries: list[str] = Field(min_length=1)
    query_records: list[EvidenceQueryV1] = Field(min_length=1)
    evidence_items: list[EvidenceItemV2] = Field(default_factory=list)
    claim_links: list[ClaimEvidenceLinkV2] = Field(default_factory=list)
    raw_retrieval_artifacts: list[ArtifactRefV1] = Field(default_factory=list)
    retrieval_tools: list[ToolIdentityV1] = Field(default_factory=list)
    prompt_version: str | None = None
    llm_processing_location: LLMProcessingLocation = LLMProcessingLocation.NOT_USED
    warnings: list[str] = Field(default_factory=list)
    provenance: ProvenanceLinkV1

    @model_validator(mode="after")
    def evidence_and_claim_links_must_be_governed(self) -> "EvidenceBundleV2":
        query_ids = [query.query_id for query in self.query_records]
        if len(query_ids) != len(set(query_ids)):
            raise ValueError("evidence query IDs must be unique")
        target_ids = {target.target_id for target in self.evidence_request.targets}
        if any(query.target_id not in target_ids for query in self.query_records):
            raise ValueError("query target is absent from EvidenceRequestV1")
        evidence_ids = [item.evidence_id for item in self.evidence_items]
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("evidence IDs must be unique after deduplication")
        known_queries = set(query_ids)
        if any(
            query_id not in known_queries
            for item in self.evidence_items
            for query_id in item.retrieval_query_ids
        ):
            raise ValueError("evidence item refers to an unknown retrieval query")
        item_by_id = {item.evidence_id: item for item in self.evidence_items}
        claim_ids = [claim.claim_id for claim in self.claim_links]
        if len(claim_ids) != len(set(claim_ids)):
            raise ValueError("claim IDs must be unique")
        for claim in self.claim_links:
            unknown = sorted(set(claim.evidence_ids) - set(item_by_id))
            if unknown:
                raise ValueError(f"claim cites evidence absent from retrieved corpus: {unknown}")
            if set(claim.supporting_spans) - set(claim.evidence_ids):
                raise ValueError("supporting spans must refer only to cited evidence IDs")
            for evidence_id, spans in claim.supporting_spans.items():
                item = item_by_id[evidence_id]
                corpus_text = "\n".join(
                    value for value in (item.title, item.abstract, item.evidence_text) if value
                )
                if any(not span or span not in corpus_text for span in spans):
                    raise ValueError("supporting evidence span is absent from retrieved text")
        return self
