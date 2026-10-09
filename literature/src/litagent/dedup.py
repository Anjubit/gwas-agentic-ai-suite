from __future__ import annotations
import re
from difflib import SequenceMatcher
from .models import Article

def norm_doi(x: str | None) -> str | None:
    if not x:
        return None
    return x.lower().replace("https://doi.org/", "").replace("http://doi.org/", "").strip()

def norm_title(s: str) -> str:
    return re.sub(r"\W+", " ", s.lower()).strip()

def _same(a: Article, b: Article) -> bool:
    if norm_doi(a.doi) and norm_doi(a.doi) == norm_doi(b.doi):
        return True
    if a.pmid and b.pmid and a.pmid == b.pmid:
        return True
    if a.pmcid and b.pmcid and a.pmcid == b.pmcid:
        return True
    if a.arxiv_id and b.arxiv_id and a.arxiv_id == b.arxiv_id:
        return True
    ta, tb = norm_title(a.title), norm_title(b.title)
    return bool(ta and tb and SequenceMatcher(None, ta, tb).ratio() >= 0.96)

def merge_articles(items: list[Article]) -> list[Article]:
    merged: list[Article] = []
    for a in items:
        hit = next((x for x in merged if _same(x, a)), None)
        if not hit:
            merged.append(a)
            continue
        # Prefer the richer value, but never discard provenance notes.
        for attr in ["abstract", "doi", "pmid", "pmcid", "arxiv_id", "url", "pdf_url",
                     "journal", "publication_type", "oa_url", "license", "cited_by_count"]:
            old = getattr(hit, attr)
            new = getattr(a, attr)
            if (not old or old == "") and new:
                setattr(hit, attr, new)
        if len(a.authors) > len(hit.authors):
            hit.authors = a.authors
        hit.is_preprint = hit.is_preprint and a.is_preprint
        if a.source not in hit.source:
            hit.source = f"{hit.source}; {a.source}"
        hit.retrieval_notes.append(f"Merged duplicate from {a.source}:{a.source_id}")
    return merged
