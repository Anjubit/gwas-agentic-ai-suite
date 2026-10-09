"""Deterministic reporting-level merging of clump leads that remain in LD (locus_merge_policy.v1).

PLINK `--clump-kb` only compares variants within a window of an index variant, so leads farther apart can still be
in LD. This step merges such leads for reporting: leads on the same chromosome whose panel r2 is strictly greater
than the policy threshold are linked, and linked leads form one locus transitively (single linkage). The primary
clumping output is not modified. Pure functions: no I/O except `load_locus_merge_policy`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field

from gwas_agentic_ai.contracts.base import ContractModel

DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[3] / "configs" / "postgwas" / "locus_merge_policy.yaml"


class LocusMergeError(ValueError):
    """The LD evidence is incomplete or invalid; no merge is reported."""


class LocusMergePolicyV1(ContractModel):
    schema_version: Literal["locus_merge_policy.v1"] = "locus_merge_policy.v1"
    policy_id: str = Field(min_length=1)
    policy_version: str = Field(min_length=1)
    r2_threshold: float = Field(ge=0, le=1)
    comparison: Literal["greater_than"]
    max_distance_bp: None = None


def load_locus_merge_policy(path: str | Path = DEFAULT_POLICY_PATH) -> LocusMergePolicyV1:
    return LocusMergePolicyV1.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


@dataclass(frozen=True)
class Lead:
    locus_id: str
    rsid: str
    chromosome: str
    position: int
    p_value: float


@dataclass(frozen=True)
class LeadPairLD:
    rsid_a: str
    rsid_b: str
    r2: float


def merge_leads_by_ld(
    leads: list[Lead], pairs: list[LeadPairLD], policy: LocusMergePolicyV1
) -> list[dict[str, object]]:
    """Return merged loci ordered by their strongest lead (p, then position), with member leads and linking pairs.

    Every same-chromosome lead pair must have exactly one finite r2; anything else raises LocusMergeError.
    """
    by_rsid = {lead.rsid: lead for lead in leads}
    if len(by_rsid) != len(leads):
        raise LocusMergeError("duplicate lead rsIDs")
    r2: dict[frozenset[str], float] = {}
    for pair in pairs:
        key = frozenset((pair.rsid_a, pair.rsid_b))
        if len(key) != 2 or not key <= set(by_rsid):
            raise LocusMergeError(f"LD pair {pair.rsid_a}/{pair.rsid_b} does not name two distinct leads")
        if key in r2:
            raise LocusMergeError(f"duplicate LD pair {pair.rsid_a}/{pair.rsid_b}")
        if not math.isfinite(pair.r2) or not 0 <= pair.r2 <= 1:
            raise LocusMergeError(f"invalid r2 {pair.r2!r} for {pair.rsid_a}/{pair.rsid_b}")
        r2[key] = pair.r2
    required = [frozenset((a.rsid, b.rsid)) for a, b in combinations(leads, 2) if a.chromosome == b.chromosome]
    missing = sorted(sorted(key) for key in required if key not in r2)
    if missing:
        raise LocusMergeError(f"r2 missing for lead pairs: {missing}")

    parent = {lead.rsid: lead.rsid for lead in leads}

    def find(rsid: str) -> str:
        while parent[rsid] != rsid:
            parent[rsid] = parent[parent[rsid]]
            rsid = parent[rsid]
        return rsid

    links = sorted((key for key in required if r2[key] > policy.r2_threshold), key=lambda k: sorted(k))
    for key in links:
        a, b = sorted(key)
        parent[find(a)] = find(b)

    order = lambda lead: (lead.p_value, lead.chromosome, lead.position, lead.rsid)  # noqa: E731
    groups: dict[str, list[Lead]] = {}
    for lead in leads:
        groups.setdefault(find(lead.rsid), []).append(lead)
    merged = []
    for index, members in enumerate(sorted(groups.values(), key=lambda g: order(min(g, key=order))), start=1):
        members = sorted(members, key=order)
        names = {lead.rsid for lead in members}
        merged.append({
            "merged_locus_id": f"M{index:04d}",
            "index_lead": members[0].rsid,
            "chromosome": members[0].chromosome,
            "span_bp": [min(l.position for l in members), max(l.position for l in members)],
            "member_leads": [{"locus_id": l.locus_id, "rsid": l.rsid, "position": l.position, "p_value": l.p_value}
                             for l in members],
            "linking_pairs": [{"rsid_a": a, "rsid_b": b, "r2": r2[frozenset((a, b))]}
                              for a, b in (sorted(k) for k in links) if {a, b} <= names],
        })
    return merged
