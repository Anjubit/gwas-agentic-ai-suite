"""PMID grounding (gwas-agentic-ai audit M6).

A PMID in model output is kept only if the PubMed tool returned it in this run and it was in the
prompt context. Any claim citing another PMID is removed and marked UNSUPPORTED; it never passes
through to the answer text.
"""

from __future__ import annotations

import pytest

from litagent import llm_reasoning
from litagent.grounding import extract_pmids, ground_pmid_citations
from litagent.models import Article


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("shown before (PMID 12345).", ["12345"]),
        ("shown before (PMID: 12345).", ["12345"]),
        ("shown before (PMID:12345).", ["12345"]),
        ("shown before (pmid:12345).", ["12345"]),
        ("see https://pubmed.ncbi.nlm.nih.gov/12345/ for details", ["12345"]),
        ("see http://www.ncbi.nlm.nih.gov/pubmed/12345", ["12345"]),
        ("see pubmed.ncbi.nlm.nih.gov/12345", ["12345"]),
        ("[PMIDs: 111, 222 and 333]", ["111", "222", "333"]),
        ("no identifier here; PMC12345 is not a PMID", []),
    ],
)
def test_extracts_every_pmid_format(text, expected):
    assert extract_pmids(text) == expected


def test_unverified_claim_is_removed_and_marked_unsupported():
    text = "Gene A is associated with trait B (PMID: 111). Gene C causes D (PMID 999). Evidence is limited."
    result = ground_pmid_citations(text, allowed_pmids={"111"})
    assert result.counts == {"cited": 2, "verified": 1, "blocked": 1}
    assert result.blocked_pmids == ["999"]
    assert "Gene A is associated with trait B (PMID: 111)." in result.text
    assert "Evidence is limited." in result.text
    assert "999" not in result.text
    assert "Gene C causes D" not in result.text
    assert "UNSUPPORTED" in result.text
    assert result.unsupported_claims == [
        {"claim": "Gene C causes D (PMID 999).", "blocked_pmids": ["999"], "status": "UNSUPPORTED"}
    ]


def test_claim_mixing_verified_and_invented_pmids_is_removed():
    result = ground_pmid_citations("X regulates Y [PMID:111; PMID:555].", allowed_pmids={"111"})
    assert "X regulates Y" not in result.text
    assert result.counts == {"cited": 2, "verified": 1, "blocked": 1}


def test_invented_pubmed_url_is_blocked():
    result = ground_pmid_citations("Z is known (https://pubmed.ncbi.nlm.nih.gov/424242/).", allowed_pmids={"111"})
    assert "424242" not in result.text
    assert result.counts["blocked"] == 1


def test_multiline_answer_keeps_structure_and_verified_claims():
    text = "Summary:\n- First point (PMID 111).\n- Second point (PMID 222).\nLimitations: abstracts only."
    result = ground_pmid_citations(text, allowed_pmids={"111"})
    lines = result.text.splitlines()
    assert lines[0] == "Summary:"
    assert lines[1] == "- First point (PMID 111)."
    assert "UNSUPPORTED" in lines[2] and "222" not in lines[2]
    assert lines[3] == "Limitations: abstracts only."


def _article(source: str, pmid: str, title: str = "t") -> Article:
    return Article(source=source, source_id=pmid, title=title, abstract="a", pmid=pmid)


def test_synthesize_allows_only_pmids_returned_by_pubmed_and_shown_in_prompt(monkeypatch):
    articles = [
        _article("PubMed", "111"),
        _article("Europe PMC", "222"),          # not returned by the PubMed tool
        _article("PubMed; Europe PMC", "333"),  # returned by PubMed, merged
    ]
    output = "A (PMID: 111). B (PMID: 222). C (PMID: 333). D (PMID: 444)."
    monkeypatch.setattr(llm_reasoning, "generate", lambda *args, **kwargs: {"text": output})
    answer = llm_reasoning.synthesize("q", articles, "ollama", "m")
    grounding = answer["pmid_grounding"]
    assert grounding["counts"] == {"cited": 4, "verified": 2, "blocked": 2}
    assert grounding["blocked_pmids"] == ["222", "444"]
    assert "222" not in answer["text"] and "444" not in answer["text"]
    assert "raw_text" not in answer


def test_pmid_truncated_out_of_the_prompt_is_blocked(monkeypatch):
    articles = [_article("PubMed", "111", title="x" * 50), _article("PubMed", "999", title="y" * 50)]
    monkeypatch.setattr(llm_reasoning, "generate", lambda *args, **kwargs: {"text": "Late claim (PMID 999)."})
    answer = llm_reasoning.synthesize("q", articles, "ollama", "m", max_chars=120)
    assert answer["pmid_grounding"]["blocked_pmids"] == ["999"]
