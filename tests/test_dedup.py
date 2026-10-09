from litagent.models import Article
from litagent.dedup import merge_articles

def test_merge_by_doi():
    a = Article(source="A", source_id="1", title="X", doi="10.1/test")
    b = Article(source="B", source_id="2", title="X richer", doi="https://doi.org/10.1/test", abstract="abc")
    out = merge_articles([a,b])
    assert len(out) == 1
    assert out[0].abstract == "abc"
