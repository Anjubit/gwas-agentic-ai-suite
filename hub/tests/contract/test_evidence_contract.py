import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.evidence import ClaimEvidenceLinkV1, ClaimSupport


def test_supported_claim_requires_evidence_id():
    with pytest.raises(ValidationError):
        ClaimEvidenceLinkV1(
            claim_id="claim-1",
            claim_text="A biological claim",
            support_status=ClaimSupport.SUPPORTED,
        )


def test_unsupported_claim_can_be_recorded_without_fabricated_source():
    result = ClaimEvidenceLinkV1(
        claim_id="claim-1",
        claim_text="An unsupported claim",
        support_status=ClaimSupport.UNSUPPORTED,
    )
    assert result.evidence_ids == []
