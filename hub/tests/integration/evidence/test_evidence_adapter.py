from __future__ import annotations

import json
import sys

import pytest

from gwas_agentic_ai.contracts.evidence import EvidenceSource
from gwas_agentic_ai.contracts.evidence import EvidenceAccessScope, EvidenceBundleV2
from gwas_agentic_ai.tools.evidence import AuthoritativeEvidenceAdapter
from gwas_agentic_ai.tools.evidence.errors import (
    EvidenceArtifactError,
    EvidenceExecutionError,
    EvidenceInputError,
)
from gwas_agentic_ai.tools.postgwas.validation import sha256_file
from tests.evidence_helpers import make_evidence_request, make_fake_litagent


def _adapter(tmp_path):
    return AuthoritativeEvidenceAdapter(
        implementation_root=make_fake_litagent(tmp_path), python_executable=sys.executable
    )


def test_artifact_level_retrieval_reload_hash_and_provenance(tmp_path):
    request = make_evidence_request(tmp_path)
    execution = _adapter(tmp_path).retrieve(request, output_dir=tmp_path / "evidence-output")
    reloaded = EvidenceBundleV2.model_validate_json(
        (tmp_path / "evidence-output" / "evidence_bundle.json").read_text(encoding="utf-8")
    )
    assert reloaded == execution.bundle
    assert execution.bundle_artifact.sha256 == sha256_file(
        tmp_path / "evidence-output" / "evidence_bundle.json"
    )
    assert len(reloaded.evidence_items) == 2
    duplicate = next(item for item in reloaded.evidence_items if item.pmid == "12345")
    assert duplicate.pmcid == "PMC999"
    assert duplicate.access_scope == EvidenceAccessScope.ABSTRACT
    assert len(duplicate.retrieval_query_ids) == 2
    assert reloaded.llm_processing_location.value == "NOT_USED"
    assert reloaded.query_records[0].expanded_queries[0] == "GENE1 disease GWAS"
    manifest = json.loads(
        (tmp_path / "evidence-output" / "evidence_integration_manifest.json").read_text()
    )
    assert manifest["llm_used"] is False
    assert manifest["evidence_bundle_artifact"]["sha256"] == execution.bundle_artifact.sha256


def test_no_results_is_explicit_empty_bundle(tmp_path):
    request = make_evidence_request(tmp_path, query="NO_RESULTS")
    execution = _adapter(tmp_path).retrieve(request, output_dir=tmp_path / "out")
    assert execution.bundle.evidence_items == []
    assert execution.bundle.warnings == ["No records retrieved for target gene-GENE1"]


def test_all_api_failures_fail_closed(tmp_path):
    request = make_evidence_request(tmp_path, query="API_FAIL")
    with pytest.raises(EvidenceExecutionError, match="all governed retrieval sources failed"):
        _adapter(tmp_path).retrieve(request, output_dir=tmp_path / "out")


def test_malformed_response_fails_closed(tmp_path):
    request = make_evidence_request(tmp_path, query="MALFORMED")
    with pytest.raises(EvidenceArtifactError, match="malformed retrieval artifact"):
        _adapter(tmp_path).retrieve(request, output_dir=tmp_path / "out")


def test_postgwas_hash_mismatch_fails_before_retrieval(tmp_path):
    request = make_evidence_request(tmp_path)
    result_path = tmp_path / "postgwas_result.json"
    result_path.write_text("tampered", encoding="utf-8")
    with pytest.raises(EvidenceInputError, match="SHA256 mismatch"):
        _adapter(tmp_path).retrieve(request, output_dir=tmp_path / "out")


def test_target_must_exist_in_governed_postgwas_artifact(tmp_path):
    request = make_evidence_request(tmp_path)
    bad = request.model_copy(deep=True)
    bad.targets[0].target_identifier = "GENE_NOT_PRESENT"
    with pytest.raises(EvidenceInputError, match="is absent"):
        _adapter(tmp_path).retrieve(bad, output_dir=tmp_path / "out")


def test_unimplemented_source_subset_and_cache_fail_closed(tmp_path):
    request = make_evidence_request(tmp_path)
    adapter = _adapter(tmp_path)
    subset = request.model_copy(deep=True)
    subset.requested_sources = [EvidenceSource.PUBMED]
    with pytest.raises(EvidenceInputError, match="combined PubMed and Europe PMC"):
        adapter.retrieve(subset, output_dir=tmp_path / "subset")

    cached = request.model_copy(deep=True)
    cached.query_policy.cache_enabled = True
    with pytest.raises(EvidenceInputError, match="no validated cache"):
        adapter.retrieve(cached, output_dir=tmp_path / "cached")
