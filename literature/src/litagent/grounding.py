"""Deterministic PMID grounding for model-written answers (gwas-agentic-ai audit M6).

Only PMIDs returned by the PubMed tool in the current run (and shown to the model) may appear in
an answer. A claim citing any other PMID is removed from the text and recorded as UNSUPPORTED; it
is never passed through.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_PLURAL = re.compile(r"\bPMIDs\s*[:#]?\s*(\d{1,9}(?:\s*(?:,|;|and|&)\s*\d{1,9})*)\b", re.IGNORECASE)
_SINGULAR = re.compile(r"\bPMID\s*[:#]?\s*(\d{1,9})\b", re.IGNORECASE)
_URL = re.compile(
    r"(?:https?://)?(?:www\.)?(?:pubmed\.ncbi\.nlm\.nih\.gov/|ncbi\.nlm\.nih\.gov/pubmed/)(\d{1,9})\b",
    re.IGNORECASE,
)
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")
_BULLET = re.compile(r"^(\s*(?:[-*•]|\d+[.)])\s+)")
UNSUPPORTED_MARKER = "[UNSUPPORTED: claim removed; it cited a PMID not returned by PubMed in this run]"


def extract_pmids(text: str) -> list[str]:
    """Every PMID mention in order of appearance (PMID 1, PMID: 1, PMID:1, PMIDs: 1, 2, PubMed URLs)."""
    found: list[tuple[int, str]] = []
    for match in _PLURAL.finditer(text):
        found.extend((match.start(), pmid) for pmid in re.findall(r"\d{1,9}", match.group(1)))
    for pattern in (_SINGULAR, _URL):
        found.extend((match.start(), match.group(1)) for match in pattern.finditer(text))
    return [pmid for _, pmid in sorted(found, key=lambda item: item[0])]


@dataclass
class GroundingResult:
    text: str
    cited_pmids: list[str]
    verified_pmids: list[str]
    blocked_pmids: list[str]
    unsupported_claims: list[dict[str, object]] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        return {"cited": len(self.cited_pmids), "verified": len(self.verified_pmids), "blocked": len(self.blocked_pmids)}

    def to_dict(self) -> dict[str, object]:
        return {
            "counts": self.counts,
            "cited_pmids": self.cited_pmids,
            "verified_pmids": self.verified_pmids,
            "blocked_pmids": self.blocked_pmids,
            "unsupported_claims": self.unsupported_claims,
        }


def _unique(values: list[str]) -> list[str]:
    return sorted(set(values), key=lambda value: (len(value), value))


def ground_pmid_citations(text: str, allowed_pmids: set[str]) -> GroundingResult:
    """Remove every claim (sentence) that cites a PMID outside ``allowed_pmids``."""
    cited = _unique(extract_pmids(text))
    unsupported: list[dict[str, object]] = []
    grounded_lines: list[str] = []
    for line in text.split("\n"):
        prefix_match = _BULLET.match(line)
        prefix = prefix_match.group(1) if prefix_match else ""
        body = line[len(prefix):]
        kept: list[str] = []
        removed_any = False
        for sentence in _SENTENCE_BREAK.split(body) if body else [""]:
            blocked = _unique([pmid for pmid in extract_pmids(sentence) if pmid not in allowed_pmids])
            if blocked:
                unsupported.append({"claim": sentence.strip(), "blocked_pmids": blocked, "status": "UNSUPPORTED"})
                if not removed_any:
                    kept.append(UNSUPPORTED_MARKER)
                removed_any = True
            else:
                kept.append(sentence)
        grounded_lines.append(prefix + " ".join(kept))
    return GroundingResult(
        text="\n".join(grounded_lines),
        cited_pmids=cited,
        verified_pmids=[pmid for pmid in cited if pmid in allowed_pmids],
        blocked_pmids=[pmid for pmid in cited if pmid not in allowed_pmids],
        unsupported_claims=unsupported,
    )
