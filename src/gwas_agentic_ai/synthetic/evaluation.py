"""Compare harmoniser outputs with the evaluation-only synthetic truth set (after the run).

Every scientific category is scored separately; no composite "accuracy" is computed. Observed values
are read from the written H1/H2/derived-GRCh38 artifacts. PASS/REVIEW/EXCLUDED uses the hub's governed
`row_disposition` rule (the same rule that derives H2 from H1).
"""

from __future__ import annotations

import csv
import gzip
import math
from collections import Counter
from pathlib import Path
from typing import Any

from gwas_agentic_ai.tools.harmonisation.analysis_ready import row_disposition

FLIP_TRANSFORMATIONS = {"ALLELE_SWAP", "SWAP_AND_COMPLEMENT"}
ALLELE_TRANSFORMATIONS = {"ALLELE_SWAP", "STRAND_COMPLEMENT", "SWAP_AND_COMPLEMENT"}
ROW_TABLE_COLUMNS = ["source_row_id", "case_id", "category", "check", "expected", "observed", "result"]


def read_table(path: Path) -> list[dict[str, str]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def _number(value: str | None) -> float | None:
    try:
        number = float(value) if value not in (None, "", "NA", "nan") else None
    except ValueError:
        return None
    return number if number is None or math.isfinite(number) else None


def _close(expected: str, observed: str | None, *, rel: float, abs_tol: float = 0.0) -> bool:
    e, o = _number(expected), _number(observed)
    return e is not None and o is not None and math.isclose(e, o, rel_tol=rel, abs_tol=abs_tol)


def _tokens(value: str | None) -> set[str]:
    return {item for item in (value or "").split(";") if item and item != "NA"}


def evaluate(
    truth: list[dict[str, str]],
    h1_rows: list[dict[str, str]],
    h2_row_ids: set[str],
    derived_rows: list[dict[str, str]] | None,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Return (row-level check table, metrics). Pure: reads nothing beyond its arguments."""
    h1 = {row["source_row_id"]: row for row in h1_rows}
    derived = {row["source_row_id"]: row for row in derived_rows or []}
    checks: list[dict[str, str]] = []
    per_row: dict[str, dict[str, bool]] = {}

    def record(t: dict[str, str], check: str, expected: str, observed: str | None, ok: bool) -> None:
        checks.append({"source_row_id": t["source_row_id"], "case_id": t["case_id"], "category": t["category"],
                       "check": check, "expected": expected, "observed": "MISSING" if observed is None else observed,
                       "result": "PASS" if ok else "FAIL"})
        per_row.setdefault(t["source_row_id"], {})[check] = ok

    for t in truth:
        row = h1.get(t["source_row_id"])
        if row is None:
            record(t, "present_in_h1", "present", None, False)
            continue
        record(t, "present_in_h1", "present", "present", True)
        record(t, "classification", t["expected_classification"], row.get("reference_alignment_status"),
               row.get("reference_alignment_status") == t["expected_classification"])
        record(t, "transformation", t["expected_transformation"], row.get("allele_transformation"),
               row.get("allele_transformation") == t["expected_transformation"])
        expected_alleles = f"{t['expected_effect_allele']}/{t['expected_other_allele']}"
        observed_alleles = f"{row.get('effect_allele')}/{row.get('other_allele')}"
        record(t, "alleles", expected_alleles, observed_alleles, expected_alleles == observed_alleles)
        record(t, "beta", t["expected_beta"], row.get("beta"), _close(t["expected_beta"], row.get("beta"), rel=1e-9, abs_tol=1e-12))
        record(t, "odds_ratio", t["expected_odds_ratio"], row.get("odds_ratio"),
               _close(t["expected_odds_ratio"], row.get("odds_ratio"), rel=1e-6))
        record(t, "eaf", t["expected_eaf"], row.get("effect_allele_frequency"),
               _close(t["expected_eaf"], row.get("effect_allele_frequency"), rel=0.0, abs_tol=1e-9))
        record(t, "pvalue", t["expected_pvalue"], row.get("pvalue"), _close(t["expected_pvalue"], row.get("pvalue"), rel=1e-9))
        disposition = row_disposition(row)
        record(t, "disposition", t["expected_disposition"], disposition, disposition == t["expected_disposition"])
        in_h2 = t["source_row_id"] in h2_row_ids
        expected_in_h2 = t["expected_disposition"] == "PASS"
        record(t, "h2_membership", "in H2" if expected_in_h2 else "absent from H2", "in H2" if in_h2 else "absent from H2",
               in_h2 == expected_in_h2)
        if t["expected_reason_tokens"] not in ("", "NA"):
            expected_tokens = _tokens(t["expected_reason_tokens"])
            observed = _tokens(row.get("qc_dropped_reason"))
            record(t, "qc_reason", ";".join(sorted(expected_tokens)), ";".join(sorted(observed)) or "NA",
                   expected_tokens <= observed)
        if t["expected_review_buckets"] not in ("", "NA"):
            expected_buckets = _tokens(t["expected_review_buckets"])
            observed = _tokens(row.get("review_buckets"))
            record(t, "review_buckets", ";".join(sorted(expected_buckets)), ";".join(sorted(observed)) or "NA",
                   expected_buckets <= observed)
        if t["expected_rsid_status"] in {"confirmed", "backfilled"}:
            observed = f"{row.get('canonical_rsid')} ({row.get('dbsnp_rsid_match_status')})"
            expected = f"{t['expected_canonical_rsid']} ({t['expected_rsid_status']})"
            record(t, "rsid", expected, observed, observed == expected)
        if t["expected_grch38_position"] not in ("", "NA") and t["expected_disposition"] == "PASS" and derived_rows is not None:
            lifted = derived.get(t["source_row_id"])
            observed = None if lifted is None else lifted.get("pos")
            record(t, "liftover_grch38", t["expected_grch38_position"], observed, observed == t["expected_grch38_position"])

    def score(name: str, rows: list[dict[str, str]], required: list[str]) -> dict[str, Any]:
        failing = []
        for t in rows:
            results = per_row.get(t["source_row_id"], {})
            if not all(results.get(check, False) for check in required if check in results or check == "present_in_h1"):
                failing.append(t["case_id"])
        return {"category": name, "checks": required, "tested": len(rows), "correct": len(rows) - len(failing),
                "incorrect": len(failing), "failing_cases": failing}

    flips = [t for t in truth if t["expected_transformation"] in FLIP_TRANSFORMATIONS]
    allele_rows = [t for t in truth if t["expected_transformation"] in ALLELE_TRANSFORMATIONS]
    metrics = {
        "total_planted_rows": len(truth),
        "total_planted_cases": len({t["case_id"] for t in truth}),
        "categories": [
            score("classification (reference alignment status)", truth, ["present_in_h1", "classification"]),
            score("allele transformations (EA/OA + transformation label)", allele_rows,
                  ["present_in_h1", "alleles", "transformation"]),
            score("beta sign flips", flips, ["present_in_h1", "beta"]),
            score("odds-ratio reciprocal transformations", flips, ["present_in_h1", "odds_ratio"]),
            score("EAF → 1 − EAF transformations", flips, ["present_in_h1", "eaf"]),
            score("no-change preservation (beta, OR, EAF, alleles)",
                  [t for t in truth if t["expected_transformation"] == "NO_CHANGE"],
                  ["present_in_h1", "alleles", "beta", "odds_ratio", "eaf"]),
            score("exclusions (EXCLUDED + reason)", [t for t in truth if t["expected_disposition"] == "EXCLUDED"],
                  ["present_in_h1", "disposition", "qc_reason", "h2_membership"]),
            score("review assignments (REVIEW + bucket)", [t for t in truth if t["expected_disposition"] == "REVIEW"],
                  ["present_in_h1", "disposition", "review_buckets", "h2_membership"]),
            score("PASS rows retained in H2", [t for t in truth if t["expected_disposition"] == "PASS"],
                  ["present_in_h1", "disposition", "h2_membership"]),
            score("reference-mismatch tests", [t for t in truth if t["category"] == "reference_mismatch"],
                  ["present_in_h1", "classification", "alleles", "disposition", "review_buckets", "h2_membership"]),
            score("palindromic tests (A/T, C/G)", [t for t in truth if t["category"].startswith("palindromic")],
                  ["present_in_h1", "classification", "alleles", "beta", "disposition", "review_buckets", "h2_membership"]),
            score("duplicate-variant tests", [t for t in truth if t["category"] == "duplicate_pair"],
                  ["present_in_h1", "disposition", "review_buckets", "h2_membership"]),
            score("rsID confirmation/backfill", [t for t in truth if t["expected_rsid_status"] in {"confirmed", "backfilled"}],
                  ["present_in_h1", "rsid"]),
            score("p-value preservation", truth, ["present_in_h1", "pvalue"]),
            score("derived GRCh38 liftover position",
                  [t for t in truth if t["expected_grch38_position"] not in ("", "NA") and t["expected_disposition"] == "PASS"],
                  ["present_in_h1", "liftover_grch38"]),
        ],
        "by_planted_category": {
            category: {
                "rows": sum(1 for t in truth if t["category"] == category),
                "all_checks_pass": sum(1 for t in truth if t["category"] == category
                                       and all(per_row.get(t["source_row_id"], {"x": False}).values())),
            }
            for category in sorted({t["category"] for t in truth})
        },
        "diagnostics": [_eaf_precision(flips, h1)],
        "checks_total": len(checks),
        "checks_failed": sum(1 for c in checks if c["result"] == "FAIL"),
        "check_failures_by_type": dict(sorted(Counter(c["check"] for c in checks if c["result"] == "FAIL").items())),
    }
    return checks, metrics


def _eaf_precision(rows: list[dict[str, str]], h1: dict[str, dict[str, str]]) -> dict[str, Any]:
    """POST-HOC diagnostic (added after synthetic run 003): does every EAF deviation fit float32 storage?

    It does not replace the pre-specified strict EAF check (abs ≤ 1e-9), which remains the reported score.
    """
    deviations = []
    for t in rows:
        observed = _number(h1.get(t["source_row_id"], {}).get("effect_allele_frequency"))
        expected = _number(t["expected_eaf"])
        if observed is not None and expected is not None:
            deviations.append(abs(observed - expected))
    return {
        "name": "EAF → 1 − EAF within float32 representation",
        "post_hoc": True,
        "rule": "abs(expected − observed) ≤ 1e-7 (float32 carries ~7 significant digits; input EAF has 4 decimals)",
        "tested": len(rows), "within": sum(1 for d in deviations if d <= 1e-7),
        "max_abs_deviation": max(deviations, default=0.0),
        "note": "Reported separately from, and never instead of, the pre-specified strict EAF check.",
    }


def transformation_examples(truth: list[dict[str, str]], h1_rows: list[dict[str, str]],
                            checks: list[dict[str, str]]) -> list[dict[str, Any]]:
    """One example per planted category: input vs observed output vs expected (from artifacts only)."""
    h1 = {row["source_row_id"]: row for row in h1_rows}
    results: dict[str, list[str]] = {}
    for check in checks:
        results.setdefault(check["source_row_id"], []).append(check["result"])
    examples, seen = [], set()
    for t in truth:
        if t["category"] in seen or t["source_row_id"] not in h1:
            continue
        seen.add(t["category"])
        row = h1[t["source_row_id"]]
        examples.append({
            "category": t["category"], "case_id": t["case_id"], "source_row_id": t["source_row_id"],
            "input": {"EA": t["input_effect_allele"], "OA": t["input_other_allele"], "beta": t["input_beta"],
                      "OR": t["input_odds_ratio"], "EAF": t["input_eaf"]},
            "observed": {"EA": row.get("effect_allele"), "OA": row.get("other_allele"), "beta": row.get("beta"),
                         "OR": row.get("odds_ratio"), "EAF": row.get("effect_allele_frequency"),
                         "status": row.get("reference_alignment_status"), "disposition": row_disposition(row)},
            "expected": {"EA": t["expected_effect_allele"], "OA": t["expected_other_allele"], "beta": t["expected_beta"],
                         "OR": t["expected_odds_ratio"], "EAF": t["expected_eaf"],
                         "status": t["expected_classification"], "disposition": t["expected_disposition"]},
            "result": "PASS" if results.get(t["source_row_id"]) and all(r == "PASS" for r in results[t["source_row_id"]]) else "FAIL",
        })
    return examples
