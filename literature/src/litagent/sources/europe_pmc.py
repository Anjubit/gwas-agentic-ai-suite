from __future__ import annotations
from ..models import Article
from ..http import HTTPClient

BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest"

def search(query: str, max_results: int = 10, client: HTTPClient | None = None) -> list[Article]:
    client = client or HTTPClient()
    r = client.get(
        f"{BASE}/search",
        params={
            "query": query,
            "format": "json",
            "resultType": "core",
            "pageSize": max_results,
        },
    ).json()
    out = []
    for x in r.get("resultList", {}).get("result", []):
        src = x.get("source", "EuropePMC")
        ext_id = x.get("id") or x.get("pmid") or x.get("pmcid") or ""
        pmcid = x.get("pmcid")
        is_preprint = str(x.get("pubType", "")).lower() == "preprint" or "preprint" in str(x.get("pubTypeList", "")).lower()
        has_ft = str(x.get("inEPMC", "")).upper() == "Y" and bool(pmcid)
        access = "FULL_TEXT_OA" if has_ft and str(x.get("isOpenAccess", "")).upper() == "Y" else (
            "PREPRINT_AVAILABLE" if is_preprint else ("ABSTRACT_ONLY" if x.get("abstractText") else "UNKNOWN_ACCESS")
        )
        try:
            year = int(x["pubYear"]) if x.get("pubYear") else None
        except ValueError:
            year = None
        authors = [a.get("fullName") for a in x.get("authorList", {}).get("author", []) if a.get("fullName")]
        out.append(Article(
            source="Europe PMC",
            source_id=str(ext_id),
            title=x.get("title") or "",
            abstract=x.get("abstractText") or "",
            authors=authors,
            year=year,
            journal=x.get("journalTitle"),
            doi=x.get("doi"),
            pmid=x.get("pmid"),
            pmcid=pmcid,
            url=f"https://europepmc.org/article/{src}/{ext_id}" if ext_id else None,
            publication_type=x.get("pubType"),
            peer_reviewed=False if is_preprint else None,
            is_preprint=is_preprint,
            access_status=access,
            oa_url=(f"https://europepmc.org/articles/{pmcid}" if has_ft else None),
            cited_by_count=x.get("citedByCount"),
        ))
    return out

def fetch_fulltext_xml(pmcid: str, client: HTTPClient | None = None) -> str:
    client = client or HTTPClient()
    return client.get(f"{BASE}/{pmcid}/fullTextXML").text
