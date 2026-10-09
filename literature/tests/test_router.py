from litagent.router import should_include_arxiv

def test_arxiv_auto_for_llm():
    assert should_include_arxiv("LLM agents for biomedical research", "auto") is True

def test_arxiv_auto_not_for_plain_gwas():
    assert should_include_arxiv("SNCA Parkinson disease GWAS", "auto") is False

def test_explicit_yes():
    assert should_include_arxiv("anything", "yes") is True
