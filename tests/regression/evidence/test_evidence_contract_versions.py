"""Evidence contract versioning: frozen Phase-1 V1 stubs versus Phase 2D V2 contracts."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.base import ProvenanceLinkV1
from gwas_agentic_ai.contracts.evidence import (
    CitationValidation,
    ClaimEvidenceLinkV1,
    EvidenceBundleV1,
    EvidenceBundleV2,
    EvidenceItemV1,
    EvidenceSource,
)
from gwas_agentic_ai.tools.evidence import AuthoritativeEvidenceAdapter
from gwas_agentic_ai.tools.postgwas.validation import sha256_file
from tests.evidence_helpers import make_evidence_request, make_fake_litagent

# Field sets and enum members of the V1 evidence contracts as committed before Phase 2D
# (tag phase2c-validated, src/gwas_agentic_ai/contracts/evidence.py).
V1_ITEM_FIELDS = {
    "schema_version", "evidence_id", "source", "source_identifier", "title", "authors",
    "publication_year", "doi", "url", "query", "retrieved_at", "access_scope",
    "supporting_text", "content_artifact", "citation_validation", "limitations",
}
V1_CLAIM_FIELDS = {
    "schema_version", "claim_id", "claim_text", "evidence_ids", "support_status",
    "supporting_spans", "evaluator", "rationale",
}
V1_BUNDLE_FIELDS = {
    "schema_version", "bundle_id", "research_question", "retrieval_queries", "evidence_items",
    "claim_links", "retrieval_tools", "prompt_version", "warnings", "provenance",
}
RECORDED_AT = datetime(2026, 1, 1, tzinfo=UTC)


def _v1_bundle() -> EvidenceBundleV1:
    item = EvidenceItemV1(
        evidence_id="pmid:12345",
        source=EvidenceSource.PUBMED,
        source_identifier="12345",
        title="GENE1 evidence",
        query="GENE1 disease GWAS",
        retrieved_at=RECORDED_AT,
        access_scope="ABSTRACT",
        citation_validation=CitationValidation.VALID,
    )
    return EvidenceBundleV1(
        bundle_id="bundle-v1",
        research_question="GENE1 disease GWAS",
        retrieval_queries=["GENE1 disease GWAS"],
        evidence_items=[item],
        provenance=ProvenanceLinkV1(run_id="run-v1", recorded_at=RECORDED_AT),
    )


def _v2_bundle_path(tmp_path):
    request = make_evidence_request(tmp_path)
    AuthoritativeEvidenceAdapter(
        implementation_root=make_fake_litagent(tmp_path), python_executable=sys.executable
    ).retrieve(request, output_dir=tmp_path / "evidence-output")
    return tmp_path / "evidence-output" / "evidence_bundle.json"


def test_v1_contract_field_sets_are_unchanged():
    assert set(EvidenceItemV1.model_fields) == V1_ITEM_FIELDS
    assert set(ClaimEvidenceLinkV1.model_fields) == V1_CLAIM_FIELDS
    assert set(EvidenceBundleV1.model_fields) == V1_BUNDLE_FIELDS


def test_v1_enums_keep_original_members():
    assert {member.value for member in CitationValidation} == {"VALID", "INVALID", "NOT_CHECKED"}
    assert {member.value for member in EvidenceSource} == {
        "PUBMED", "PUBMED_CENTRAL", "EUROPE_PMC", "GWAS_CATALOG", "OTHER_CURATED",
    }


def test_v1_access_scope_remains_free_text():
    item = _v1_bundle().evidence_items[0].model_copy(update={"access_scope": "CURATED_SUMMARY"})
    assert EvidenceItemV1.model_validate(item.model_dump()).access_scope == "CURATED_SUMMARY"


def test_v1_bundle_serialization_is_stable():
    assert _v1_bundle().model_dump(mode="json") == {
        "schema_version": "evidence_bundle.v1",
        "bundle_id": "bundle-v1",
        "research_question": "GENE1 disease GWAS",
        "retrieval_queries": ["GENE1 disease GWAS"],
        "evidence_items": [{
            "schema_version": "evidence_item.v1",
            "evidence_id": "pmid:12345",
            "source": "PUBMED",
            "source_identifier": "12345",
            "title": "GENE1 evidence",
            "authors": [],
            "publication_year": None,
            "doi": None,
            "url": None,
            "query": "GENE1 disease GWAS",
            "retrieved_at": "2026-01-01T00:00:00Z",
            "access_scope": "ABSTRACT",
            "supporting_text": None,
            "content_artifact": None,
            "citation_validation": "VALID",
            "limitations": [],
        }],
        "claim_links": [],
        "retrieval_tools": [],
        "prompt_version": None,
        "warnings": [],
        "provenance": ProvenanceLinkV1(run_id="run-v1", recorded_at=RECORDED_AT).model_dump(mode="json"),
    }


def test_v2_artifact_reports_v2_schema_versions(tmp_path):
    payload = json.loads(_v2_bundle_path(tmp_path).read_text(encoding="utf-8"))
    assert payload["schema_version"] == "evidence_bundle.v2"
    assert {item["schema_version"] for item in payload["evidence_items"]} == {"evidence_item.v2"}
    assert EvidenceBundleV2.model_validate(payload).schema_version == "evidence_bundle.v2"


def test_v2_artifact_is_not_accepted_as_v1(tmp_path):
    with pytest.raises(ValidationError):
        EvidenceBundleV1.model_validate_json(_v2_bundle_path(tmp_path).read_text(encoding="utf-8"))


def test_v1_artifact_is_not_accepted_as_v2():
    with pytest.raises(ValidationError):
        EvidenceBundleV2.model_validate(_v1_bundle().model_dump(mode="json"))


@pytest.mark.parametrize(
    "field", ["evidence_request", "query_records", "bundle_artifact_id", "provenance"]
)
def test_v2_missing_lineage_or_provenance_fails_closed(tmp_path, field):
    payload = json.loads(_v2_bundle_path(tmp_path).read_text(encoding="utf-8"))
    del payload[field]
    with pytest.raises(ValidationError):
        EvidenceBundleV2.model_validate(payload)


def test_v2_write_reload_validate_sha256_round_trip(tmp_path):
    path = _v2_bundle_path(tmp_path)
    manifest = json.loads(
        (tmp_path / "evidence-output" / "evidence_integration_manifest.json").read_text(encoding="utf-8")
    )
    assert sha256_file(path) == manifest["evidence_bundle_artifact"]["sha256"]
    reloaded = EvidenceBundleV2.model_validate_json(path.read_text(encoding="utf-8"))
    rewritten = tmp_path / "rewritten_bundle.json"
    rewritten.write_text(reloaded.model_dump_json(indent=2), encoding="utf-8")
    assert sha256_file(rewritten) == sha256_file(path)
