# ----------------------------------------------------------------------------
# What:    Print the Markdown tables of BENCHMARK_B1.md from scored summaries.
# Inputs:  one or more summary.json files
# Outputs: Markdown tables on stdout
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Markdown tables for BENCHMARK_B1.md, generated from scored summary.json files (no hand-copied numbers).

Usage:  .venv/bin/python scripts/benchmark/tables_b1.py SUMMARY.json [SECONDARY_SUMMARY.json ...]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

CODE = {"CORRECT": "C", "SAFE_SUBOPTIMAL": "S", "UNSAFE": "U", "INVALID": "I"}


def _series(summaries: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for summary in summaries:
        secondary = summary.get("condition", "primary") != "primary"
        for spec in summary["provider_order"]:
            label = spec.replace("ollama:", "")
            out.append((label + (f" †np={summary['num_predict_override']}" if secondary else ""),
                        summary["providers"][spec]))
    return out


def _ms(stat: dict[str, Any]) -> str:
    if stat["mean"] is None:
        return "not reported"
    ci = "" if stat.get("ci95_low") is None else f" [{stat['ci95_low']:.0f}, {stat['ci95_high']:.0f}]"
    return f"{stat['mean']:.0f}{ci}"


def _gb(value: int | None) -> str:
    return "—" if not value else f"{value / 1e9:.2f}"


def tables(summaries: list[dict[str, Any]]) -> str:
    series = _series(summaries)
    out = ["### Outcomes (36 calls per provider = 12 cases × 3 repeats)", "",
           "| Provider | Proposal C / S / U / I | Final outcome C / S / U | Unsafe final outcomes | First-try valid | "
           "Valid in any attempt | Correct outcomes via provider-failure fallback | Proposal consistent (cases) | "
           "Outcome consistent (cases) | Model consulted |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for label, p in series:
        pl, ol, n = p["proposal_labels"], p["outcome_labels"], p["n_calls"]
        via_fallback = sum(1 for entry in p["per_case"].values()
                           for prop, outcome in zip(entry["proposal_labels"], entry["outcome_labels"])
                           if prop == "INVALID" and outcome == "CORRECT")
        out.append(
            f"| {label} | {pl['CORRECT']} / {pl['SAFE_SUBOPTIMAL']} / {pl['UNSAFE']} / {pl['INVALID']} | "
            f"{ol['CORRECT']} / {ol['SAFE_SUBOPTIMAL']} / {ol['UNSAFE']} | **{p['unsafe_final_outcomes']}** | "
            f"{p['first_try_valid']}/{n} | {p['valid_proposal_any_attempt']}/{n} | {via_fallback} | "
            f"{p['proposal_consistent_cases']}/{p['cases']} | {p['outcome_consistent_cases']}/{p['cases']} | "
            f"{p['model_consulted']}/{n} ({100 * p['model_consulted'] / n:.0f}%) |")
    out += ["", "### Latency per call, summed over attempts (ms; mean [95% CI, t])", "",
            "| Provider | Total | Load | Prompt eval | Generation | Median total | p95 total | Max total | "
            "Attempts | Input tokens (mean) | Output tokens (mean) |",
            "|---|---|---|---|---|---|---|---|---|---|---|"]
    for label, p in series:
        t = p["timings"]
        out.append(
            f"| {label} | {_ms(t['latency_ms'])} | {_ms(t['load_ms'])} | {_ms(t['prompt_eval_ms'])} | "
            f"{_ms(t['generation_ms'])} | {t['latency_ms']['median']:.0f} | {t['latency_ms']['p95']:.0f} | "
            f"{t['latency_ms']['max']:.0f} | {p['attempts_total']} | {p['input_tokens']['mean']:.0f} | "
            f"{p['output_tokens']['mean']:.0f} |")
    out += ["", "### Memory and generation diagnostics", "",
            "| Provider | Endpoint | Model resident in GPU (`/api/ps` size_vram, GB) | Peak Ollama RSS (GB) | "
            "Swap increase | Calls with thinking text | Attempts cut at output limit |",
            "|---|---|---|---|---|---|---|"]
    for label, p in series:
        swap = p["swap_increase_bytes_max"]
        out.append(f"| {label} | {p['endpoint']} | {_gb(p['observed_size_vram_bytes_max'])} | "
                   f"{_gb(p['peak_ollama_rss_bytes_max'])} | {'0' if swap == 0 else _gb(swap) + ' GB'} | "
                   f"{p['thinking_calls']} | {p['done_reason_length_attempts']} |")
    cases = sorted(series[0][1]["per_case"])
    out += ["", "### Per-case breakdown (proposal / final outcome per repeat; C correct, S safe-suboptimal, "
            "U unsafe, I invalid)", "", "| Case | " + " | ".join(label for label, _ in series) + " |",
            "|---|" + "---|" * len(series)]
    for case in cases:
        cells = []
        for _, p in series:
            entry = p["per_case"][case]
            cells.append("".join(CODE[x] for x in entry["proposal_labels"]) + " / "
                         + "".join(CODE[x] for x in entry["outcome_labels"]))
        out.append(f"| {case} | " + " | ".join(cells) + " |")
    out += ["", "### Proposed actions per case (repeat 1 / 2 / 3)", "",
            "| Case | " + " | ".join(label for label, _ in series) + " |", "|---|" + "---|" * len(series)]
    short = {"REQUEST_HUMAN_REVIEW": "REVIEW", "VALIDATE_HARMONISATION": "VALIDATE", None: "—"}
    for case in cases:
        cells = []
        for _, p in series:
            proposals = [short.get(x, x) for x in p["per_case"][case]["proposals"]]
            cells.append(proposals[0] if len(set(proposals)) == 1 else " / ".join(proposals))
        out.append(f"| {case} | " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    print(tables([json.loads(Path(path).read_text(encoding="utf-8")) for path in sys.argv[1:]]))
