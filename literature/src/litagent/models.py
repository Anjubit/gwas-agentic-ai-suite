from __future__ import annotations
from typing import Optional, Literal
from pydantic import BaseModel, Field

AccessStatus = Literal[
    "FULL_TEXT_OA",
    "OA_LINK_AVAILABLE",
    "ABSTRACT_ONLY",
    "PAYWALLED_OR_RESTRICTED",
    "PREPRINT_AVAILABLE",
    "UNKNOWN_ACCESS",
]

class Article(BaseModel):
    source: str
    source_id: str
    title: str
    abstract: str = ""
    authors: list[str] = Field(default_factory=list)
    year: Optional[int] = None
    journal: Optional[str] = None
    doi: Optional[str] = None
    pmid: Optional[str] = None
    pmcid: Optional[str] = None
    arxiv_id: Optional[str] = None
    url: Optional[str] = None
    pdf_url: Optional[str] = None
    publication_type: Optional[str] = None
    peer_reviewed: Optional[bool] = None
    is_preprint: bool = False
    access_status: AccessStatus = "UNKNOWN_ACCESS"
    oa_url: Optional[str] = None
    license: Optional[str] = None
    cited_by_count: Optional[int] = None
    retrieval_notes: list[str] = Field(default_factory=list)

class SearchRun(BaseModel):
    query: str
    expanded_queries: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    include_arxiv: str = "auto"
    created_at: str
    articles: list[Article] = Field(default_factory=list)
