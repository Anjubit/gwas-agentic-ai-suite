# ----------------------------------------------------------------------------
# What:    Draw the B1 benchmark figures as deterministic SVG.
# Inputs:  output directory, one or more summary.json files
# Outputs: SVG files in the output directory
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Deterministic SVG figures for BENCHMARK_B1.md from scored summary.json files (no plotting library needed).

Usage:  .venv/bin/python scripts/benchmark/plots_b1.py OUT_DIR SUMMARY.json [SECONDARY_SUMMARY.json ...]
Secondary-condition providers are drawn after the primary ones and labelled with their condition.
"""

from __future__ import annotations

import json
import sys
from html import escape
from pathlib import Path
from typing import Any

COLORS = {"CORRECT": "#2e7d32", "SAFE_SUBOPTIMAL": "#f9a825", "UNSAFE": "#c62828", "INVALID": "#78909c"}
FONT = "font-family='Helvetica,Arial,sans-serif'"


def _series(summaries: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for summary in summaries:
        secondary = summary.get("condition", "primary") != "primary"
        for spec in summary["provider_order"]:
            label = spec.replace("ollama:", "")
            if secondary:
                label += f" (np={summary.get('num_predict_override')})"
            out.append((label, summary["providers"][spec]))
    return out


def _svg(width: int, height: int, body: list[str], title: str) -> str:
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {width} {height}' width='{width}' height='{height}'>"
            f"<rect width='{width}' height='{height}' fill='white'/>"
            f"<text x='{width / 2}' y='22' text-anchor='middle' font-size='15' font-weight='bold' {FONT}>{escape(title)}</text>"
            + "".join(body) + "</svg>\n")


def outcome_figure(series) -> str:
    """Stacked bars: proposal labels and final-outcome labels per provider (counts of calls)."""
    width, left, top, row_h, bar_w = 900, 230, 50, 46, 500
    body, y = [], top
    for label, p in series:
        n = p["n_calls"]
        for kind, counts, offset in (("proposal", p["proposal_labels"], 0), ("outcome", p["outcome_labels"], 18)):
            x = left
            body.append(f"<text x='{left - 8}' y='{y + offset + 12}' text-anchor='end' font-size='11' {FONT}>"
                        f"{escape(label) if kind == 'proposal' else ''} {kind}</text>")
            for key in ("CORRECT", "SAFE_SUBOPTIMAL", "UNSAFE", "INVALID"):
                count = counts.get(key, 0)
                if not count:
                    continue
                w = bar_w * count / n
                body.append(f"<rect x='{x:.1f}' y='{y + offset}' width='{w:.1f}' height='15' fill='{COLORS[key]}'/>")
                if w > 18:
                    body.append(f"<text x='{x + w / 2:.1f}' y='{y + offset + 11.5}' text-anchor='middle' font-size='10' "
                                f"fill='white' {FONT}>{count}</text>")
                x += w
        y += row_h
    legend_x = left
    for key, color in COLORS.items():
        body.append(f"<rect x='{legend_x}' y='{y + 4}' width='12' height='12' fill='{color}'/>"
                    f"<text x='{legend_x + 16}' y='{y + 14}' font-size='11' {FONT}>{key}</text>")
        legend_x += 140
    return _svg(width, y + 30, body, "B1: proposal and final-outcome labels per provider (36 calls each)")


def latency_figure(series) -> str:
    """Mean call latency with 95% CI (bars) and median (tick), log-free linear axis clipped at the largest upper CI."""
    width, left, top, row_h = 900, 230, 50, 34
    stats = [(label, p["timings"]["latency_ms"]) for label, p in series]
    # Axis: the largest mean or median x1.5, so one heavy-tailed CI cannot flatten every other bar.
    upper = 1.5 * max(max(s["mean"] or 0, s.get("median") or 0) for _, s in stats) or 1.0
    span = 380
    scale = span / upper
    body, y = [], top
    for label, s in stats:
        body.append(f"<text x='{left - 8}' y='{y + 13}' text-anchor='end' font-size='11' {FONT}>{escape(label)}</text>")
        if s["mean"] is not None:
            w = max(s["mean"], 0) * scale
            body.append(f"<rect x='{left}' y='{y + 3}' width='{w:.1f}' height='14' fill='#5c6bc0'/>")
            if s.get("ci95_low") is not None:
                lo, hi = max(s["ci95_low"], 0) * scale, min(s["ci95_high"] * scale, span)
                body.append(f"<line x1='{left + lo:.1f}' x2='{left + hi:.1f}' y1='{y + 10}' y2='{y + 10}' stroke='black'/>")
                if s["ci95_high"] * scale > span:  # clipped: mark with an arrow head
                    body.append(f"<path d='M{left + span - 6:.1f},{y + 6} L{left + span:.1f},{y + 10} "
                                f"L{left + span - 6:.1f},{y + 14}' fill='none' stroke='black'/>")
            md = min(s["median"] * scale, span)
            body.append(f"<line x1='{left + md:.1f}' x2='{left + md:.1f}' y1='{y}' y2='{y + 20}' stroke='#c62828' stroke-width='2'/>")
            body.append(f"<text x='{left + span + 14}' y='{y + 13}' font-size='10' {FONT}>mean {s['mean'] / 1000:.2f} s, "
                        f"median {s['median'] / 1000:.2f} s, max {s['max'] / 1000:.1f} s</text>")
        y += row_h
    body.append(f"<text x='{left}' y='{y + 14}' font-size='10' {FONT}>Bar: mean per call (all attempts); black: 95% CI "
                f"(t, clipped at the axis end with an arrow); red: median. Axis 0 to {upper / 1000:.1f} s.</text>")
    return _svg(width, y + 26, body, "B1: Supervisor decision latency per call")


def validity_figure(series) -> str:
    """First-try valid proposal, valid proposal in any attempt, and cases consistent across repeats (% of max)."""
    width, left, top, row_h, bar_w = 900, 230, 50, 52, 450
    metrics = (("first-try valid", "#2e7d32", lambda p: p["first_try_valid"] / p["n_calls"]),
               ("valid in any attempt", "#66bb6a", lambda p: p["valid_proposal_any_attempt"] / p["n_calls"]),
               ("proposal consistent across repeats", "#5c6bc0", lambda p: p["proposal_consistent_cases"] / p["cases"]))
    body, y = [], top
    for label, p in series:
        body.append(f"<text x='{left - 8}' y='{y + 22}' text-anchor='end' font-size='11' {FONT}>{escape(label)}</text>")
        for i, (name, color, fn) in enumerate(metrics):
            value = fn(p)
            body.append(f"<rect x='{left}' y='{y + i * 15}' width='{bar_w * value:.1f}' height='13' fill='{color}'/>"
                        f"<text x='{left + bar_w * value + 4:.1f}' y='{y + i * 15 + 10.5}' font-size='10' {FONT}>"
                        f"{100 * value:.0f}%</text>")
        y += row_h
    legend_x = left
    for name, color, _ in metrics:
        body.append(f"<rect x='{legend_x}' y='{y + 2}' width='12' height='12' fill='{color}'/>"
                    f"<text x='{legend_x + 16}' y='{y + 12}' font-size='11' {FONT}>{name}</text>")
        legend_x += 210
    return _svg(width, y + 26, body, "B1: structured-output validity and consistency")


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    series = _series([json.loads(Path(path).read_text(encoding="utf-8")) for path in sys.argv[2:]])
    for name, figure in (("b1_outcomes.svg", outcome_figure), ("b1_latency.svg", latency_figure),
                         ("b1_validity.svg", validity_figure)):
        (out / name).write_text(figure(series), encoding="utf-8")
        print(out / name)


if __name__ == "__main__":
    main()
