from __future__ import annotations
import os
from urllib.parse import quote
from ..http import HTTPClient

BASE = "https://api.crossref.org/works"

def lookup_doi(doi: str, client: HTTPClient | None = None) -> dict:
    client = client or HTTPClient()
    params = {}
    if os.getenv("CROSSREF_EMAIL"):
        params["mailto"] = os.getenv("CROSSREF_EMAIL")
    r = client.get(f"{BASE}/{quote(doi, safe='')}", params=params).json()
    return r.get("message", {})
