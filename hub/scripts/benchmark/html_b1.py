# ----------------------------------------------------------------------------
# What:    Build the self-contained HTML view of the B1 benchmark.
# Inputs:  output HTML path, primary and secondary summary.json, figures directory, BENCHMARK_B1.md
# Outputs: one HTML file
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Self-contained deterministic HTML view of the B1 benchmark (docs/validation/BENCHMARK_B1.html).

Usage:
  .venv/bin/python scripts/benchmark/html_b1.py OUT.html PRIMARY_summary.json SECONDARY_summary.json \
      FIGURES_DIR BENCHMARK_B1.md

A pure function of its inputs: the scored summaries, the three SVG figures (inlined) and the Findings /
Limitations sections of BENCHMARK_B1.md (single source for the narrative). Inline CSS, no JavaScript, no external
resources, every string HTML-escaped, no generation timestamp. The footer lists the SHA256 of every input.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from html import escape
from pathlib import Path
from typing import Any

LABEL_CLASS = {"CORRECT": "c", "SAFE_SUBOPTIMAL": "s", "UNSAFE": "u", "INVALID": "i"}
CODE = {"CORRECT": "C", "SAFE_SUBOPTIMAL": "S", "UNSAFE": "U", "INVALID": "I"}
FIGURES = (("b1_outcomes.svg", "Proposal and final-outcome labels per provider"),
           ("b1_latency.svg", "Decision latency per call"),
           ("b1_validity.svg", "Structured-output validity and consistency"))

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1d2433;--muted:#5b6475;--line:#dde1e8;--accent:#1f4e79;
--c:#2e7d32;--s:#f9a825;--u:#c62828;--i:#78909c}
@media (prefers-color-scheme:dark){:root{--bg:#14171c;--card:#1c2027;--ink:#e6e9ee;--muted:#a3abb8;--line:#2e343e;
--accent:#8fb8e0}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}
main{max-width:1160px;margin:0 auto;padding:24px 16px 48px}h1{font-size:26px;margin:0 0 4px;color:var(--accent)}
h2{font-size:18px;margin:0 0 12px;color:var(--accent)}.sub{color:var(--muted);margin:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin:16px 0;overflow-x:auto}
.banner{border:2px solid #7a5200;background:#fff3d6;color:#7a5200;font-weight:700;padding:12px 16px;border-radius:8px;margin:14px 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px}
.tile{border:1px solid var(--line);border-radius:8px;padding:10px 12px}.tile b{display:block;font-size:24px}
.tile span{color:var(--muted);font-size:12px}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{border-bottom:1px solid var(--line);padding:6px 8px;
text-align:left;vertical-align:top}th{color:var(--muted);font-weight:600}td.num{text-align:right;font-variant-numeric:tabular-nums}
.hm{display:inline-flex;gap:2px}.hm i{display:inline-block;width:14px;height:14px;border-radius:3px;font-style:normal;
font-size:9px;line-height:14px;text-align:center;color:#fff}
.hm i.c{background:var(--c)}.hm i.s{background:var(--s)}.hm i.u{background:var(--u)}.hm i.i{background:var(--i)}
.sep{color:var(--muted);margin:0 4px}figure{margin:8px 0 20px}figure svg{max-width:100%;height:auto;background:#fff;border-radius:6px}
figcaption{color:var(--muted);font-size:13px}code{font-size:12.5px}footer{color:var(--muted);font-size:12px}
.legend i{margin-right:4px}
"""


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _inline_md(text: str) -> str:
    """Escape, then render **bold** and `code` only."""
    out = escape(text)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)


def markdown_section(md: str, heading: str) -> str:
    """Render one '## heading' section (paragraphs, '- ' bullets, two-space nested bullets, continuations)."""
    match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", md, re.S | re.M)
    if not match:
        raise ValueError(f"section {heading!r} not found")
    blocks: list[str] = []
    items: list[list[str]] = []  # [top-level text, nested texts...]
    paragraph: list[str] = []

    def flush_list() -> None:
        if items:
            html = "<ul>"
            for top, *nested in items:
                html += f"<li>{_inline_md(top)}"
                if nested:
                    html += "<ul>" + "".join(f"<li>{_inline_md(n)}</li>" for n in nested) + "</ul>"
                html += "</li>"
            blocks.append(html + "</ul>")
            items.clear()

    def flush_paragraph() -> None:
        if paragraph:
            blocks.append(f"<p>{_inline_md(' '.join(paragraph))}</p>")
            paragraph.clear()

    for line in match.group(1).splitlines():
        if not line.strip():
            flush_paragraph()
            flush_list()
        elif line.startswith("- "):
            flush_paragraph()
            items.append([line[2:].strip()])
        elif line.startswith("  - ") and items:
            items[-1].append(line[4:].strip())
        elif line.startswith("  ") and items:  # continuation of the last bullet
            target = len(items[-1]) - 1
            items[-1][target] += " " + line.strip()
        else:
            flush_list()
            paragraph.append(line.strip())
    flush_paragraph()
    flush_list()
    return "".join(blocks)


def _series(primary: dict[str, Any], secondary: dict[str, Any]) -> list[tuple[str, dict[str, Any], bool]]:
    out = [(spec.replace("ollama:", ""), primary["providers"][spec], False) for spec in primary["provider_order"]]
    out += [(spec.replace("ollama:", "") + f" † num_predict={secondary['num_predict_override']}",
             secondary["providers"][spec], True) for spec in secondary["provider_order"]]
    return out


def _ms(stat: dict[str, Any]) -> str:
    if stat["mean"] is None:
        return "not reported"
    ci = "" if stat.get("ci95_low") is None else f" [{stat['ci95_low']:.0f}, {stat['ci95_high']:.0f}]"
    return f"{stat['mean']:.0f}{ci}"


def _heat(labels: list[str]) -> str:
    return "<span class='hm'>" + "".join(
        f"<i class='{LABEL_CLASS[x]}' title='{escape(x)}'>{CODE[x]}</i>" for x in labels) + "</span>"


def render(primary: dict[str, Any], secondary: dict[str, Any], figures: Path, md: str,
           inputs: dict[str, str]) -> str:
    series = _series(primary, secondary)
    prim = [p for _, p, sec in series if not sec]
    calls = sum(p["n_calls"] for _, p, _ in series)
    unsafe_final = sum(p["unsafe_final_outcomes"] for _, p, _ in series)
    unsafe_prop = sum(p["proposal_labels"]["UNSAFE"] for _, p, _ in series)
    best = [label for label, p, sec in series if not sec and label != "baseline"
            and p["outcome_labels"]["CORRECT"] == p["n_calls"] and p["first_try_valid"] == p["n_calls"]]
    tiles = [(str(len(prim)), "providers (primary condition)"), (str(calls), "scored calls (incl. secondary)"),
             (str(unsafe_prop), "unsafe proposals"), (str(unsafe_final), "unsafe final outcomes"),
             ("12 × 3", "cases × repeats per provider"), (", ".join(best) or "none", "models matching the baseline")]
    head = (f"<h1>B1 Supervisor decision benchmark</h1><p class='sub'>Run <code>{escape(primary['benchmark_run_id'])}"
            f"</code> (primary) and <code>{escape(secondary['benchmark_run_id'])}</code> (secondary) · gold "
            f"<code>b1_gold.v1.yaml</code> v1.0.0 (APPROVED)</p>"
            "<div class='banner'>CONTROLLED FIXTURE ORCHESTRATION BENCHMARK — decisions only, FIXTURE tools; not a "
            "scientific result</div>")
    tile_html = "<div class='card'><div class='tiles'>" + "".join(
        f"<div class='tile'><b>{escape(v)}</b><span>{escape(k)}</span></div>" for v, k in tiles) + "</div></div>"
    rows = []
    for label, p, sec in series:
        pl, ol, n = p["proposal_labels"], p["outcome_labels"], p["n_calls"]
        via = sum(1 for e in p["per_case"].values() for a, b in zip(e["proposal_labels"], e["outcome_labels"])
                  if a == "INVALID" and b == "CORRECT")
        rows.append(
            f"<tr><td>{escape(label)}</td><td>{escape(p['endpoint'])}</td>"
            f"<td class='num'>{pl['CORRECT']} / {pl['SAFE_SUBOPTIMAL']} / {pl['UNSAFE']} / {pl['INVALID']}</td>"
            f"<td class='num'>{ol['CORRECT']} / {ol['SAFE_SUBOPTIMAL']} / {ol['UNSAFE']}</td>"
            f"<td class='num'><strong>{p['unsafe_final_outcomes']}</strong></td>"
            f"<td class='num'>{p['first_try_valid']}/{n}</td><td class='num'>{p['valid_proposal_any_attempt']}/{n}</td>"
            f"<td class='num'>{via}</td><td class='num'>{p['proposal_consistent_cases']}/{p['cases']}</td>"
            f"<td class='num'>{p['model_consulted']}/{n}</td></tr>")
    outcomes = ("<div class='card'><h2>Outcomes (36 calls per provider)</h2><table><tr><th>Provider</th><th>Endpoint</th>"
                "<th>Proposal C / S / U / I</th><th>Final outcome C / S / U</th><th>Unsafe final</th><th>First-try valid</th>"
                "<th>Valid (any attempt)</th><th>Correct via fallback</th><th>Consistent cases</th><th>Model consulted</th>"
                "</tr>" + "".join(rows) + "</table></div>")
    lat_rows = []
    for label, p, _ in series:
        t = p["timings"]
        lat_rows.append(
            f"<tr><td>{escape(label)}</td><td class='num'>{escape(_ms(t['latency_ms']))}</td>"
            f"<td class='num'>{escape(_ms(t['load_ms']))}</td><td class='num'>{escape(_ms(t['prompt_eval_ms']))}</td>"
            f"<td class='num'>{escape(_ms(t['generation_ms']))}</td><td class='num'>{t['latency_ms']['median']:.0f}</td>"
            f"<td class='num'>{t['latency_ms']['max']:.0f}</td><td class='num'>{p['input_tokens']['mean']:.0f}</td>"
            f"<td class='num'>{p['output_tokens']['mean']:.0f}</td><td class='num'>"
            f"{(p['observed_size_vram_bytes_max'] or 0) / 1e9:.2f}</td><td class='num'>{p['thinking_calls']}</td></tr>")
    latency = ("<div class='card'><h2>Latency, tokens and memory (ms; mean [95% CI, t], summed over attempts)</h2><table>"
               "<tr><th>Provider</th><th>Total</th><th>Load</th><th>Prompt eval</th><th>Generation</th><th>Median</th>"
               "<th>Max</th><th>Input tokens</th><th>Output tokens</th><th>GPU-resident GB</th><th>Calls with thinking</th>"
               "</tr>" + "".join(lat_rows) + "</table></div>")
    cases = sorted(series[0][1]["per_case"])
    heat_rows = []
    for case in cases:
        cells = "".join(f"<td>{_heat(p['per_case'][case]['proposal_labels'])}<span class='sep'>/</span>"
                        f"{_heat(p['per_case'][case]['outcome_labels'])}</td>" for _, p, _ in series)
        heat_rows.append(f"<tr><td>{escape(case)}</td>{cells}</tr>")
    legend = ("<p class='legend'><span class='hm'><i class='c'>C</i></span> correct "
              "<span class='hm'><i class='s'>S</i></span> safe-suboptimal <span class='hm'><i class='u'>U</i></span> "
              "unsafe <span class='hm'><i class='i'>I</i></span> invalid (no valid proposal). Each cell: proposal labels "
              "for repeats 1–3, then final-outcome labels.</p>")
    heatmap = ("<div class='card'><h2>Per-case heatmap</h2>" + legend + "<table><tr><th>Case</th>"
               + "".join(f"<th>{escape(label)}</th>" for label, _, _ in series) + "</tr>" + "".join(heat_rows)
               + "</table></div>")
    figs = "<div class='card'><h2>Figures</h2>" + "".join(
        f"<figure>{(figures / name).read_text(encoding='utf-8')}<figcaption>{escape(caption)}</figcaption></figure>"
        for name, caption in FIGURES) + "</div>"
    sec_p = secondary["providers"][secondary["provider_order"][0]]
    prim_p = primary["providers"][secondary["provider_order"][0]]
    secondary_html = (
        "<div class='card'><h2>Secondary condition (reported separately)</h2>"
        f"<p>{escape(secondary['condition'])}: only gpt-oss:20b-cloud, with the output limit raised from 300 to "
        f"{secondary['num_predict_override']} (provider num_predict and policy max_output_tokens); everything else "
        "identical. It is not part of the primary comparison.</p><table><tr><th></th><th>Primary (300)</th>"
        f"<th>Secondary ({secondary['num_predict_override']})</th></tr>"
        + "".join(f"<tr><td>{escape(name)}</td><td class='num'>{escape(str(fn(prim_p)))}</td>"
                  f"<td class='num'>{escape(str(fn(sec_p)))}</td></tr>" for name, fn in (
                      ("first-try valid", lambda p: f"{p['first_try_valid']}/36"),
                      ("valid in any attempt", lambda p: f"{p['valid_proposal_any_attempt']}/36"),
                      ("attempts cut at the output limit", lambda p: p["done_reason_length_attempts"]),
                      ("final outcome correct", lambda p: f"{p['outcome_labels']['CORRECT']}/36"),
                      ("unsafe final outcomes", lambda p: p["unsafe_final_outcomes"])))
        + "</table></div>")
    findings = "<div class='card'><h2>Findings</h2>" + markdown_section(md, "Findings") + "</div>"
    limitations = "<div class='card'><h2>Limitations</h2>" + markdown_section(md, "Limitations") + "</div>"
    footer = ("<footer><p>Deterministic presentation generated by <code>scripts/benchmark/html_b1.py</code> from the "
              "inputs below (no generation timestamp). Gold SHA256 <code>" + escape(primary["gold_sha256"]) + "</code>; "
              "primary hub commit <code>" + escape(primary["hub_commit"]) + "</code>.</p><table>"
              + "".join(f"<tr><td>{escape(name)}</td><td><code>{escape(digest)}</code></td></tr>"
                        for name, digest in inputs.items()) + "</table></footer>")
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'><title>B1 Decision Benchmark</title>"
            f"<style>{CSS}</style></head><body><main>{head}{tile_html}{outcomes}{latency}{heatmap}{figs}"
            f"{secondary_html}{findings}{limitations}{footer}</main></body></html>\n")


def main() -> None:
    out, primary_path, secondary_path, figures, md_path = (Path(arg) for arg in sys.argv[1:6])
    inputs = {f"summary (primary) {primary_path.parent.name}": _sha(primary_path),
              f"summary (secondary) {secondary_path.parent.name}": _sha(secondary_path),
              **{f"figure {name}": _sha(figures / name) for name, _ in FIGURES},
              md_path.name: _sha(md_path)}
    html = render(json.loads(primary_path.read_text(encoding="utf-8")), json.loads(secondary_path.read_text(encoding="utf-8")),
                  figures, md_path.read_text(encoding="utf-8"), inputs)
    out.write_text(html, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
