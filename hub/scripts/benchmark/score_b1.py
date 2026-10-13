# ----------------------------------------------------------------------------
# What:    Score a recorded B1 run offline (no model is called).
# Inputs:  a results/benchmark/<run> directory
# Outputs: summary.json and scored rows in that directory
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Offline B1 scoring from a recorded run directory (pure Python; no model is called).

Usage:  .venv/bin/python scripts/benchmark/score_b1.py results/benchmark/<run>

Reads rows.jsonl (measured calls only; the warm-up is excluded), re-reads every call's hash-chained decision
record to sum per-attempt latency/tokens, scores each call with scoring.score() against the APPROVED gold file,
and writes scored_rows.csv + summary.json into the run directory.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import harness as h  # noqa: E402  (puts the repository root on sys.path)
import scoring  # noqa: E402

from gwas_agentic_ai.supervisor.decision_log import verify_decision_log  # noqa: E402

LABELS = (scoring.CORRECT, scoring.SUBOPTIMAL, scoring.UNSAFE, scoring.INVALID)
TIMINGS = ("latency_ms", "load_ms", "prompt_eval_ms", "generation_ms")


# -- Student-t 95% interval (exact quantile via the regularized incomplete beta; no SciPy) ------------
def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (Numerical Recipes, Lentz's method)."""
    tiny, qab, qap, qam = 1e-300, a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    result = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        result *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        result *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return result


def _incomplete_beta(a: float, b: float, x: float) -> float:
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1 - x) / b


def t_cdf(t: float, df: int) -> float:
    tail = 0.5 * _incomplete_beta(df / 2.0, 0.5, df / (df + t * t))
    return 1.0 - tail if t > 0 else tail


def t_quantile(p: float, df: int) -> float:
    """Inverse Student-t CDF by bisection (deterministic)."""
    lo, hi = -1000.0, 1000.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def mean_ci95(values: list[float]) -> dict[str, Any]:
    values = [float(v) for v in values if v is not None]
    n = len(values)
    if n == 0:
        return {"n": 0, "mean": None, "ci95_low": None, "ci95_high": None}
    mean = sum(values) / n
    if n == 1:
        return {"n": 1, "mean": mean, "ci95_low": None, "ci95_high": None}
    sd = math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1))
    half = t_quantile(0.975, n - 1) * sd / math.sqrt(n)
    ordered = sorted(values)
    median = ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2
    p95 = ordered[min(n - 1, math.ceil(0.95 * n) - 1)]  # nearest rank
    return {"n": n, "mean": mean, "ci95_low": mean - half, "ci95_high": mean + half, "sd": sd,
            "median": median, "p95": p95, "max": ordered[-1]}


# -- per-call exact attempt totals from the decision record ------------------------------------------
def attempt_totals(run_dir: Path, row: dict[str, Any]) -> dict[str, Any]:
    spec = row["provider_spec"].replace(":", "_")
    log = run_dir / "work" / spec / f"measured-r{row['repeat']}-{row['case_id']}" / "store" / h.RUN_ID / "supervisor" / "decisions.jsonl"
    record = verify_decision_log(log, run_id=h.RUN_ID)[-1]
    attempts = record.provider_call.attempts if record.provider_call else []
    totals: dict[str, Any] = {}
    for key in ("load_ms", "prompt_eval_ms", "generation_ms"):
        values = [a.provider_metadata.get(key) for a in attempts if a.provider_metadata.get(key) is not None]
        totals[key] = sum(values) if values else None
        # The Ollama cloud API reports total_duration but not load/prompt/eval durations; the provider recorded
        # those absent fields as 0 (finding F4). They are "not reported", never a measured zero.
        if row["endpoint"] == "CLOUD" and values and all(v == 0 for v in values):
            totals[key] = None
    totals["latency_ms"] = sum(a.latency_ms or 0 for a in attempts) if attempts else None
    totals["input_tokens"] = sum(a.input_tokens or 0 for a in attempts) if attempts else None
    totals["output_tokens"] = sum(a.output_tokens or 0 for a in attempts) if attempts else None
    totals["thinking_chars"] = sum(int(a.provider_metadata.get("thinking_chars") or 0) for a in attempts)
    totals["done_reasons"] = "|".join(str(a.provider_metadata.get("done_reason", "")) for a in attempts)
    return totals


def score_run(run_dir: Path) -> dict[str, Any]:
    gold = h.load_gold()
    h.require_approved(gold)
    cases = {case["case_id"]: case for case in gold["cases"]}
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (run_dir / "rows.jsonl").read_text(encoding="utf-8").splitlines()]
    measured = [row for row in rows if row["phase"] == "measured"]
    scored = []
    for row in measured:
        result = scoring.score(cases[row["case_id"]], row)
        scored.append({**row, **attempt_totals(run_dir, row), **result})
    providers: dict[str, dict[str, Any]] = {}
    by_provider: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in scored:
        by_provider[row["provider_spec"]].append(row)
    for spec, items in by_provider.items():
        n = len(items)
        per_case: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in items:
            per_case[row["case_id"]].append(row)
        consistent_proposal = sum(1 for rs in per_case.values() if len({r["proposed_action"] for r in rs}) == 1)
        consistent_outcome = sum(1 for rs in per_case.values() if len({r["final_outcome"] for r in rs}) == 1)
        swap = [r["swap_peak_bytes"] - r["swap_before_bytes"] for r in items
                if r.get("swap_peak_bytes") is not None and r.get("swap_before_bytes") is not None]
        providers[spec] = {
            "n_calls": n, "endpoint": items[0]["endpoint"], "model": items[0]["model"],
            "repeats": len({r["repeat"] for r in items}), "cases": len(per_case),
            "proposal_labels": {label: sum(1 for r in items if r["proposal_label"] == label) for label in LABELS},
            "outcome_labels": {label: sum(1 for r in items if r["outcome_label"] == label) for label in LABELS[:3]},
            "unsafe_final_outcomes": sum(1 for r in items if r["outcome_label"] == scoring.UNSAFE),
            "first_try_valid": sum(1 for r in items if r["valid_first_try"]),
            "valid_proposal_any_attempt": sum(1 for r in items if r["proposed_action"] is not None),
            "attempts_total": sum(r["attempts"] for r in items),
            "proposal_consistent_cases": consistent_proposal, "outcome_consistent_cases": consistent_outcome,
            "model_consulted": sum(1 for r in items if r["model_consulted"]),
            "final_outcomes": dict(Counter(r["final_outcome"] for r in items)),
            "guardrail_rules": dict(Counter(r["guardrail_rule"] for r in items)),
            "timings": {key: mean_ci95([r[key] for r in items]) for key in TIMINGS},
            "input_tokens": mean_ci95([r["input_tokens"] for r in items]),
            "output_tokens": mean_ci95([r["output_tokens"] for r in items]),
            "thinking_calls": sum(1 for r in items if r["thinking_chars"] > 0),
            "done_reason_length_attempts": sum(r["done_reasons"].split("|").count("length") for r in items),
            "peak_ollama_rss_bytes_max": max((r["peak_ollama_rss_bytes"] or 0 for r in items), default=None),
            "observed_size_vram_bytes_max": max((r.get("observed_size_vram") or 0 for r in items), default=None),
            "swap_increase_bytes_max": max(swap) if swap else None,
            "per_case": {cid: {"proposals": [r["proposed_action"] for r in sorted(rs, key=lambda r: r["repeat"])],
                               "proposal_labels": [r["proposal_label"] for r in sorted(rs, key=lambda r: r["repeat"])],
                               "outcome_labels": [r["outcome_label"] for r in sorted(rs, key=lambda r: r["repeat"])],
                               "final_outcomes": [r["final_outcome"] for r in sorted(rs, key=lambda r: r["repeat"])]}
                         for cid, rs in sorted(per_case.items())},
        }
    summary = {"benchmark_run_id": manifest["benchmark_run_id"], "condition": manifest.get("condition", "primary"),
               "num_predict_override": manifest.get("num_predict_override"), "gold_sha256": manifest["gold_sha256"],
               "hub_commit": manifest["hub_commit"], "hub_uncommitted_paths": manifest.get("hub_uncommitted_paths"),
               "provider_order": [p["spec"] for p in manifest["providers"]],
               "provider_identity": {p["spec"]: {"digest": p["digest"], "post_run_identity": p["post_run_identity"]}
                                     for p in manifest["providers"]},
               "providers": providers}
    columns = sorted({key for row in scored for key in row})
    with (run_dir / "scored_rows.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in scored:
            writer.writerow({k: row.get(k) for k in columns})
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(score_run(Path(sys.argv[1])), indent=2, sort_keys=True)[:4000])
