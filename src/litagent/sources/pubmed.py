from __future__ import annotations
import os
import xml.etree.ElementTree as ET
from urllib.parse import urlencode
from ..models import Article
from ..http import HTTPClient

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

def search(query: str, max_results: int = 10, client: HTTPClient | None = None) -> list[Article]:
    client = client or HTTPClient()
    params = {
        "db": "pubmed",
        "term": query,
        "retmode": "json",
        "retmax": max_results,
        "sort": "relevance",
    }
    if os.getenv("NCBI_EMAIL"):
        params["email"] = os.getenv("NCBI_EMAIL")
    ids = client.get(f"{BASE}/esearch.fcgi", params=params).json()["esearchresult"]["idlist"]
    if not ids:
        return []
    fetch = client.get(
        f"{BASE}/efetch.fcgi",
        params={"db": "pubmed", "id": ",".join(ids), "retmode": "xml"}
    )
    root = ET.fromstring(fetch.text)
    out = []
    for item in root.findall(".//PubmedArticle"):
        med = item.find("MedlineCitation")
        art = med.find("Article") if med is not None else None
        if art is None:
            continue
        pmid = med.findtext("PMID") or ""
        title = "".join(art.find("ArticleTitle").itertext()) if art.find("ArticleTitle") is not None else ""
        abstract = "\n".join("".join(x.itertext()) for x in art.findall("Abstract/AbstractText"))
        authors = []
        for a in art.findall("AuthorList/Author"):
            coll = a.findtext("CollectiveName")
            if coll:
                authors.append(coll)
            else:
                nm = " ".join(filter(None, [a.findtext("ForeName"), a.findtext("LastName")]))
                if nm:
                    authors.append(nm)
        journal = art.findtext("Journal/Title")
        year_text = art.findtext("Journal/JournalIssue/PubDate/Year") or med.findtext("DateCompleted/Year")
        try:
            year = int(year_text) if year_text else None
        except ValueError:
            year = None

        doi = None
        pmcid = None
        for aid in item.findall(".//ArticleId"):
            kind = aid.attrib.get("IdType")
            if kind == "doi":
                doi = aid.text
            elif kind == "pmc":
                pmcid = aid.text

        pubtypes = [x.text for x in art.findall("PublicationTypeList/PublicationType") if x.text]
        is_preprint = any("preprint" in (x or "").lower() for x in pubtypes)
        out.append(Article(
            source="PubMed",
            source_id=pmid,
            title=title,
            abstract=abstract,
            authors=authors,
            year=year,
            journal=journal,
            doi=doi,
            pmid=pmid,
            pmcid=pmcid,
            url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            publication_type=", ".join(pubtypes) if pubtypes else None,
            peer_reviewed=False if is_preprint else True,
            is_preprint=is_preprint,
            access_status="ABSTRACT_ONLY" if abstract else "UNKNOWN_ACCESS",
        ))
    return out
