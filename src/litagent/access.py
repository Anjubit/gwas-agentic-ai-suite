from __future__ import annotations
from .models import Article
from .sources.openalex import resolve_doi, best_oa
from .http import HTTPClient

def resolve_access(article: Article, client: HTTPClient | None = None) -> Article:
    client = client or HTTPClient()

    if article.is_preprint:
        article.access_status = "PREPRINT_AVAILABLE"
        return article

    if article.pmcid and article.access_status == "FULL_TEXT_OA":
        return article

    if article.doi:
        try:
            work = resolve_doi(article.doi, client=client)
            loc = best_oa(work)
            article.cited_by_count = article.cited_by_count or work.get("cited_by_count")
            if loc:
                oa_url = loc.get("pdf_url") or loc.get("landing_page_url")
                if oa_url:
                    article.oa_url = oa_url
                    article.access_status = "OA_LINK_AVAILABLE"
                article.license = article.license or loc.get("license")
                return article
            if article.abstract:
                article.access_status = "ABSTRACT_ONLY"
            else:
                article.access_status = "PAYWALLED_OR_RESTRICTED"
        except Exception as e:
            article.retrieval_notes.append(f"OpenAlex access resolution failed: {type(e).__name__}")
            if article.abstract:
                article.access_status = "ABSTRACT_ONLY"
    return article
