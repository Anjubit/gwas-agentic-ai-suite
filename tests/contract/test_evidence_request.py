from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.base import ProvenanceLinkV1, ToolIdentityV1
from gwas_agentic_ai.contracts.evidence import (
    CitationIdentityStatus,
    ClaimEvidenceLinkV2,
    ClaimSupport,
    ClaimValidationLevel,
    EvidenceAccessScope,
    EvidenceBundleV2,
    EvidenceItemV2,
    EvidenceSource,
    LLMProcessingLocation,
)
from tests.evidence_helpers import make_evidence_request


def _item() -> EvidenceItemV2:
    return EvidenceItemV2(
        evidence_id="pmid:12345",
        source=EvidenceSource.PUBMED,
        sources=[EvidenceSource.PUBMED],
        source_identifier="12345",
        pmid="12345",
        title="GENE1 evidence",
        abstract="A specific supporting sentence.",
        retrieval_query_ids=["evidence-1:gene-GENE1:pubmed"],
        query="GENE1 disease GWAS",
        retrieved_at=datetime.now(UTC),
        access_scope=EvidenceAccessScope.ABSTRACT,
        citation_validation=CitationIdentityStatus.CITATION_SOURCE_AVAILABLE,
    )


def _bundle(tmp_path, claim: ClaimEvidenceLinkV2) -> dict:
    request = make_evidence_request(tmp_path)
    return {
        "bundle_id": "evidence-1-bundle",
        "bundle_artifact_id": "evidence-1-bundle:artifact",
        "research_question": "GENE1 disease GWAS",
        "evidence_request": request,
        "retrieval_queries": ["GENE1 disease GWAS"],
        "query_records": [{
            "query_id": "evidence-1:gene-GENE1:pubmed",
            "target_id": "gene-GENE1",
            "source": "PUBMED",
            "original_query": "GENE1 disease GWAS",
            "executed_query": "GENE1 disease GWAS",
            "expanded_queries": ["GENE1 disease GWAS"],
            "expansion_method": "DETERMINISTIC_RULES",
            "searched_at": datetime.now(UTC),
            "result_identifiers": ["pmid:12345"],
            "retrieval_limit": 5,
        }],
        "evidence_items": [_item()],
        "claim_links": [claim],
        "llm_processing_location": LLMProcessingLocation.NOT_USED,
        "provenance": ProvenanceLinkV1(run_id="run-evidence", recorded_at=datetime.now(UTC)),
    }


def test_request_is_bound_to_successful_postgwas_result(tmp_path):
    request = make_evidence_request(tmp_path)
    assert request.originating_analysis_id == request.postgwas_result.analysis_id
    assert request.targets[0].source_artifact == request.postgwas_result.gene_ranking_artifact


def test_invented_citation_is_rejected(tmp_path):
    claim = ClaimEvidenceLinkV2(
        claim_id="claim-1",
        claim_text="Invented support",
        evidence_ids=["pmid:99999"],
        citation_status=CitationIdentityStatus.CITATION_NOT_IN_CORPUS,
        support_status=ClaimSupport.UNSUPPORTED,
        validation_level=ClaimValidationLevel.CLAIM_UNSUPPORTED,
    )
    with pytest.raises(ValidationError, match="absent from retrieved corpus"):
        EvidenceBundleV2.model_validate(_bundle(tmp_path, claim))


def test_evidence_span_must_be_literal_retrieved_text(tmp_path):
    claim = ClaimEvidenceLinkV2(
        claim_id="claim-1",
        claim_text="GENE1 has support",
        evidence_ids=["pmid:12345"],
        citation_status=CitationIdentityStatus.CITATION_SOURCE_AVAILABLE,
        support_status=ClaimSupport.SUPPORTED,
        validation_level=ClaimValidationLevel.CLAIM_HAS_EVIDENCE_SPAN,
        supporting_spans={"pmid:12345": ["fabricated span"]},
    )
    with pytest.raises(ValidationError, match="span is absent"):
        EvidenceBundleV2.model_validate(_bundle(tmp_path, claim))


def test_support_validation_requires_named_evaluator(tmp_path):
    claim = ClaimEvidenceLinkV2(
        claim_id="claim-1",
        claim_text="GENE1 has support",
        evidence_ids=["pmid:12345"],
        citation_status=CitationIdentityStatus.CITATION_SOURCE_AVAILABLE,
        support_status=ClaimSupport.SUPPORTED,
        validation_level=ClaimValidationLevel.CLAIM_SUPPORT_VALIDATED,
        supporting_spans={"pmid:12345": ["A specific supporting sentence."]},
        evaluator=ToolIdentityV1(name="reviewed-validator", version="1"),
    )
    assert EvidenceBundleV2.model_validate(_bundle(tmp_path, claim)).claim_links[0] == claim
