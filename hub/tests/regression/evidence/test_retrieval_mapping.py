from datetime import UTC, datetime

from gwas_agentic_ai.contracts.evidence import EvidenceAccessScope, EvidenceSource
from gwas_agentic_ai.tools.evidence.adapter import _article_to_item, _merge_item


def test_pubmed_europe_pmc_duplicates_merge_by_pmid_without_fulltext_claim():
    first = _article_to_item({
        "source": "PubMed", "source_id": "123", "title": "Study", "pmid": "123",
        "doi": "https://doi.org/10.1/ABC", "abstract": "Abstract text.",
        "access_status": "ABSTRACT_ONLY",
    }, query_id="q-pubmed", query="query", retrieved_at=datetime.now(UTC))
    second = _article_to_item({
        "source": "Europe PMC", "source_id": "MED:123", "title": "Study", "pmid": "123",
        "pmcid": "PMC123", "doi": "10.1/abc", "abstract": "Abstract text.",
        "authors": ["A", "B"], "access_status": "FULL_TEXT_OA",
    }, query_id="q-epmc", query="query", retrieved_at=datetime.now(UTC))
    merged = _merge_item(first, second)
    assert merged.evidence_id == "pmid:123"
    assert merged.doi == "10.1/abc"
    assert merged.sources == [EvidenceSource.PUBMED, EvidenceSource.EUROPE_PMC]
    assert merged.retrieval_query_ids == ["q-pubmed", "q-epmc"]
    assert merged.access_scope == EvidenceAccessScope.ABSTRACT
    assert any("full text was not retrieved" in note for note in merged.limitations)


def test_record_without_abstract_is_title_only():
    item = _article_to_item({
        "source": "PubMed", "source_id": "456", "title": "Title", "pmid": "456",
        "abstract": "", "access_status": "UNKNOWN_ACCESS",
    }, query_id="q", query="query", retrieved_at=datetime.now(UTC))
    assert item.access_scope == EvidenceAccessScope.TITLE_ONLY
