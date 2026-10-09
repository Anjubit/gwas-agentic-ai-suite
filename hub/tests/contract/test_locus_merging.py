"""Reporting-level lead merging (locus_merge_policy.v1): r2 > threshold at any distance, single linkage, fail closed."""

from __future__ import annotations

import math

import pytest

from gwas_agentic_ai.reporting.locus_merging import (
    Lead,
    LeadPairLD,
    LocusMergeError,
    load_locus_merge_policy,
    merge_leads_by_ld,
)

POLICY = load_locus_merge_policy()
LEADS = [Lead("L1", "rsA", "1", 100, 1e-20), Lead("L2", "rsB", "1", 900_000, 1e-10),
         Lead("L3", "rsC", "1", 2_000_000, 1e-12), Lead("L4", "rsD", "1", 3_000_000, 1e-9)]


def pairs(**values):
    names = {"A": "rsA", "B": "rsB", "C": "rsC", "D": "rsD"}
    out = []
    for key in ("AB", "AC", "AD", "BC", "BD", "CD"):
        out.append(LeadPairLD(names[key[0]], names[key[1]], values.get(key, 0.0)))
    return out


def test_committed_policy_merges_above_0_1_at_any_distance():
    assert (POLICY.r2_threshold, POLICY.comparison, POLICY.max_distance_bp) == (0.1, "greater_than", None)


def test_leads_in_ld_at_any_distance_are_merged():
    merged = merge_leads_by_ld(LEADS, pairs(AB=0.5), POLICY)
    assert [[m["rsid"] for m in locus["member_leads"]] for locus in merged] == [["rsA", "rsB"], ["rsC"], ["rsD"]]


def test_merging_is_transitive_single_linkage():
    merged = merge_leads_by_ld(LEADS, pairs(AB=0.3, BC=0.2), POLICY)
    assert [m["rsid"] for m in merged[0]["member_leads"]] == ["rsA", "rsC", "rsB"]
    assert len(merged) == 2


def test_r2_equal_to_threshold_does_not_merge():
    assert len(merge_leads_by_ld(LEADS, pairs(AB=0.1), POLICY)) == 4


def test_index_lead_is_the_strongest_member():
    merged = merge_leads_by_ld(LEADS, pairs(CD=0.4), POLICY)
    assert [locus["index_lead"] for locus in merged] == ["rsA", "rsC", "rsB"]


def test_missing_pair_fails_closed():
    with pytest.raises(LocusMergeError, match="r2 missing"):
        merge_leads_by_ld(LEADS, pairs()[:-1], POLICY)


def test_non_finite_r2_fails_closed():
    bad = pairs()
    bad[0] = LeadPairLD("rsA", "rsB", math.nan)
    with pytest.raises(LocusMergeError, match="invalid r2"):
        merge_leads_by_ld(LEADS, bad, POLICY)


def test_leads_on_different_chromosomes_need_no_pair_and_never_merge():
    leads = [Lead("L1", "rsA", "1", 100, 1e-20), Lead("L2", "rsB", "2", 100, 1e-10)]
    assert len(merge_leads_by_ld(leads, [], POLICY)) == 2
