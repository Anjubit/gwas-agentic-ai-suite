from __future__ import annotations
import xml.etree.ElementTree as ET
from ..models import Article
from ..http import HTTPClient

API = "https://export.arxiv.org/api/query"
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"

def search(query: str, max_results: int = 10, client: HTTPClient | None = None) -> list[Article]:
    client = client or HTTPClient(min_interval=3.1)
    # arXiv requests benefit from a conservative request rate.
    r = client.get(
        API,
        params={
            "search_query": f"all:{query}",
            "start": 0,
            "max_results": max_results,
            "sortBy": "relevance",
        },
    )
    root = ET.fromstring(r.text)
    out = []
    for e in root.findall(f"{ATOM}entry"):
        entry_url = e.findtext(f"{ATOM}id") or ""
        arxiv_id = entry_url.rstrip("/").split("/")[-1]
        title = " ".join((e.findtext(f"{ATOM}title") or "").split())
        abstract = " ".join((e.findtext(f"{ATOM}summary") or "").split())
        published = e.findtext(f"{ATOM}published") or ""
        year = int(published[:4]) if len(published) >= 4 and published[:4].isdigit() else None
        authors = [a.findtext(f"{ATOM}name") for a in e.findall(f"{ATOM}author") if a.findtext(f"{ATOM}name")]
        doi = e.findtext(f"{ARXIV}doi")
        pdf = None
        for link in e.findall(f"{ATOM}link"):
            if link.attrib.get("type") == "application/pdf" or link.attrib.get("title") == "pdf":
                pdf = link.attrib.get("href")
        cats = [c.attrib.get("term") for c in e.findall(f"{ATOM}category") if c.attrib.get("term")]
        out.append(Article(
            source="arXiv",
            source_id=arxiv_id,
            title=title,
            abstract=abstract,
            authors=authors,
            year=year,
            journal="arXiv",
            doi=doi,
            arxiv_id=arxiv_id,
            url=entry_url,
            pdf_url=pdf or f"https://arxiv.org/pdf/{arxiv_id}",
            publication_type="Preprint",
            peer_reviewed=False,
            is_preprint=True,
            access_status="PREPRINT_AVAILABLE",
            oa_url=pdf or entry_url,
            retrieval_notes=[f"arXiv categories: {', '.join(cats)}"] if cats else [],
        ))
    return out
