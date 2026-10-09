from __future__ import annotations
import os
from urllib.parse import quote
from ..http import HTTPClient

BASE = "https://api.openalex.org"

def resolve_doi(doi: str, client: HTTPClient | None = None) -> dict:
    client = client or HTTPClient()
    params = {}
    if os.getenv("OPENALEX_API_KEY"):
        params["api_key"] = os.getenv("OPENALEX_API_KEY")
    url = f"{BASE}/works/https://doi.org/{quote(doi, safe=':/')}"
    return client.get(url, params=params).json()

def best_oa(work: dict) -> dict | None:
    return work.get("best_oa_location")
