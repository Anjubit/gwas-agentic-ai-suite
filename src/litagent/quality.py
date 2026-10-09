from __future__ import annotations
from .models import Article

def evidence_label(a: Article) -> tuple[str, int]:
    """
    Transparent heuristic for report triage, not a validated risk-of-bias tool.
    Returns (label, score 0-100).
    """
    score = 40
    typ = (a.publication_type or "").lower()
    title = a.title.lower()

    if a.is_preprint:
        score -= 18
    if "meta-analysis" in typ or "meta analysis" in title:
        score += 20
    if "systematic review" in typ or "systematic review" in title:
        score += 15
    if "randomized" in title or "randomised" in title:
        score += 12
    if "genome-wide association" in title or "gwas" in title:
        score += 8
    if a.abstract:
        score += 5
    if a.doi:
        score += 4
    if a.pmid:
        score += 4
    if a.pmcid:
        score += 4
    if a.access_status == "FULL_TEXT_OA":
        score += 4
    if a.cited_by_count:
        score += min(8, int(a.cited_by_count > 20) * 4 + int(a.cited_by_count > 100) * 4)

    score = max(0, min(100, score))
    label = "Higher-priority" if score >= 68 else ("Moderate-priority" if score >= 48 else "Context / preprint")
    return label, score
