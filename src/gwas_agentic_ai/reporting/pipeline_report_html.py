"""Standalone HTML for PipelineReportV1 (extends the Supervisor final-report renderer).

`render_pipeline_html(report, figures)` is a pure function: it reads no files, computes no scientific values,
escapes every dynamic string, uses inline CSS and inline SVG only (no scripts, no network). It reuses the Supervisor
report's page shell, badges, tables and the overview/human-review sections. Display rounding (r2 to 4 decimals,
latency in seconds) affects presentation only; exact values are in the report JSON and in cell titles.
"""

from __future__ import annotations

from typing import Any

from gwas_agentic_ai.contracts.pipeline_report import PipelineReportV1
from gwas_agentic_ai.contracts.supervisor import ExecutionMode
from gwas_agentic_ai.supervisor.report import FIXTURE_WARNING, GATE_LABELS, gate_status
from gwas_agentic_ai.supervisor.report_html import _dl, _hash, _section, _table, badge, e, page, render_sections

_EXTRA_CSS = """
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin-top:14px}
.tile{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--card)}
.tile b{display:block;font-size:22px;color:var(--accent);font-variant-numeric:tabular-nums}
.tile span{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
.figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(480px,1fr));gap:12px;margin-top:12px}
a{color:var(--accent)}td code{word-break:normal;white-space:nowrap}
.figs figure{margin:0;border:1px solid var(--line);border-radius:8px;padding:6px;background:#fff}
.figs figcaption{font-size:12px;color:#5b6475;padding:4px 2px 0}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
td.heat{text-align:center;font-variant-numeric:tabular-nums;color:#1d2433}
.callout{border-left:4px solid var(--accent);padding:8px 12px;background:var(--bg);border-radius:4px;margin:12px 0}
.reserved{border:2px dashed var(--line);border-radius:8px;padding:14px;color:var(--muted)}
h3{font-size:15px;margin:18px 0 8px}
"""
_TILES = (("rows_in", "Rows in (H1)"), ("rows_out", "Rows out (H2)"), ("allele_swaps", "Allele swaps"),
          ("review_rows", "Review rows"), ("loci", "Clump loci"), ("merged_loci", "LD-merged loci"),
          ("genes", "Ranked genes"), ("papers", "Papers"), ("human_reviews", "Human reviews"))


def _num(value: Any) -> str:
    return e("n/a" if value is None else f"{value:,}" if isinstance(value, int) else value)


def _figure(figures: dict[str, str], name: str, caption: str) -> str:
    svg = figures.get(name)
    return f"<figure>{svg}<figcaption>{e(caption)}</figcaption></figure>" if svg else ""


def _figs(figures: dict[str, str], items: list[tuple[str, str]]) -> str:
    body = "".join(_figure(figures, name, caption) for name, caption in items)
    return f'<div class="figs">{body}</div>' if body else ""


def _counts_table(title: str, counts: dict[str, int] | None) -> str:
    if not counts:
        return ""
    return f"<h3>{e(title)}</h3>" + _table(["Value", "Rows"], [[f"<code>{e(k)}</code>", _num(v)] for k, v in counts.items()])


def _heat(value: float | None) -> str:
    """Solid white→#1f4e79 shading (readable in light and dark themes); bold above 0.1."""
    if value is None:
        return '<td class="heat" style="background:#fff">n/a</td>'
    t = min(max(value, 0.0), 1.0)
    rgb = ",".join(str(round(255 + t * (c - 255))) for c in (31, 78, 121))
    weight = "font-weight:700;" if value > 0.1 else ""
    ink = "#fff" if t > 0.5 else "#1d2433"
    return f'<td class="heat" style="background:rgb({rgb});color:{ink};{weight}" title="{e(value)}">{value:.4f}</td>'


def _header(report: PipelineReportV1) -> str:
    sup = report.supervisor_report
    real = sup.execution_mode == ExecutionMode.REAL
    banner = ('<div class="banner real">Declared execution mode: REAL — all registered scientific tools were declared '
              "as real implementations.</div>" if real else
              f'<div class="banner" role="alert">{e(FIXTURE_WARNING)} (execution mode: {e(sup.execution_mode.value)})</div>')
    tiles = "".join(f'<div class="tile"><b>{_num(report.summary.get(key))}</b><span>{e(label)}</span></div>'
                    for key, label in _TILES)
    return (
        "<header><h1>GWAS Pipeline Report</h1>"
        f'<p class="sub">Run <code>{e(report.run_id)}</code> · generated {e(report.generated_at.isoformat())} · '
        f"final status {badge(sup.stage.value)} · {e(sup.termination_reason.value if sup.termination_reason else 'not terminated')}</p>"
        f'{banner}<div class="tiles">{tiles}</div>'
        '<p class="note">Every number on this page is copied or counted from run artifacts whose SHA256 matched the run\'s '
        "SHA256SUMS, or from SHA256-verified external inputs bound to this run (see Provenance).</p></header>"
    )


def _build(report: PipelineReportV1, figures: dict[str, str]) -> str:
    b = report.build
    if not b.get("available"):
        return _section("Genome build", '<p class="note">No build resolution in this run.</p>', "build")
    c, gate = b.get("coordinate", {}), report.supervisor_report.build.get("gate", {})
    rows = [("Resolved build", f"<strong>{e(b['genome_build'])}</strong> · {e(b['status'])} · confidence {e(b['confidence'])}"),
            ("Gate", f"{badge(gate.get('status'))} <code>{e(gate.get('rule_id'))}</code> · contract decision {e(b['gate_decision'])}"),
            ("Method", e(b["method"])),
            ("GRCh37 match rate", f"{e(c.get('grch37_match_rate'))} ({_num(c.get('grch37_matches'))} matches)"),
            ("GRCh38 match rate", f"{e(c.get('grch38_match_rate'))} ({_num(c.get('grch38_matches'))} matches)"),
            ("Margin", e(c.get("match_rate_margin"))),
            ("Variants sampled / evaluable", f"{_num(c.get('variants_sampled'))} / {_num(c.get('variants_evaluable'))}"),
            ("Sampling", e(", ".join(f"{k} {v}" for k, v in b.get("sampling", {}).items()) or None)),
            ("Thresholds", e(", ".join(f"{k} {v}" for k, v in (c.get("thresholds") or {}).items()) or None))]
    warnings = "".join(f"<li>{e(w)}</li>" for w in b.get("warnings", []))
    return _section("Genome build", '<div class="grid2">' + _dl(rows) + _figs(figures, [
        ("build_rates", "Match rates copied from the build-resolution contract")]) + "</div>"
        + (f"<h3>Resolver warnings</h3><ul>{warnings}</ul>" if warnings else ""), "build")


def _harmonisation(report: PipelineReportV1, figures: dict[str, str]) -> str:
    h = report.harmonisation
    if not h.get("available"):
        return _section("Harmonisation", '<p class="note">No harmonised output in this run.</p>', "harmonisation")
    sup = report.supervisor_report.harmonisation
    gates = [(label, f"{badge(gate_status(sup.get(key) or {}))} " + e(", ".join(
        f"{k} {v}" for k, v in (sup.get(key) or {}).items() if k not in {"requires_review", "consistency"})))
        for key, label in GATE_LABELS.items()]
    d = h["dispositions"]
    rows = [("H1 rows (full)", _num(h["h1_rows"])), ("H2 rows (analysis-ready)", _num(h["h2_rows"])),
            ("PASS / REVIEW / EXCLUDED", f"{_num(d['PASS'])} / {_num(d['REVIEW'])} / {_num(d['EXCLUDED'])}"),
            ("Output build", e(h["output_build"])), *gates]
    if h.get("allele_swap_cross_check"):
        x = h["allele_swap_cross_check"]
        rows.append(("ALLELE_SWAP cross-check", f"manifest {_num(x['manifest'])} = H1 column {_num(x['h1_column'])}"))
    transformations = _table(["Transformation", "Rows considered", "Rows changed", "Rows failed"], [
        [f"<code>{e(t['transformation'])}</code>", _num(t["rows_considered"]), _num(t["rows_changed"]), _num(t["rows_failed"])]
        for t in h["transformations"]])
    return _section("Harmonisation", _dl(rows) + "<h3>Transformations</h3>" + transformations
                    + _counts_table("Allele transformation (H1 column)", h.get("allele_transformation"))
                    + _counts_table("Reference-alignment status (H1)", h.get("reference_alignment_status"))
                    + _counts_table("Review buckets (H1)", h.get("review_buckets"))
                    + _counts_table("Review/exclusion reasons (non-PASS H1 rows)", h.get("qc_dropped_reasons"))
                    + _figs(figures, [("disposition", "H1 disposition"), ("transformations", "Transformations"),
                                      ("reference_alignment_status", "Reference alignment"),
                                      ("qc_dropped_reasons", "Review/exclusion reasons")]), "harmonisation")


def _qc(report: PipelineReportV1, figures: dict[str, str]) -> str:
    q = report.qc
    if not q.get("available"):
        return _section("QC (H2)", '<p class="note">No analysis-ready rows in this run.</p>', "qc")
    rows = [("H2 rows", _num(q["rows"])), ("Chromosomes plotted", e(", ".join(q["chromosomes"]) or None)),
            ("Not plotted (non-autosomal)", e(q["not_plotted_chromosomes"] or "none")),
            ("λGC", f'<strong title="{e(q["lambda_gc"])}">{q["lambda_gc"]:.4f}</strong> — {e(q["lambda_gc_method"])}'),
            ("p < 5e-8", _num(q["genome_wide_significant"])), ("Minimum p", e(q["min_p"]))]
    for key, label in (("beta", "BETA"), ("eaf", "EAF")):
        item = q.get(key) or {}
        rows.append((label, e(f"{item.get('values')} values, {item.get('missing')} NA") if item.get("available")
                     else e(item.get("reason", "not available"))))
    return _section("QC (H2 analysis-ready rows)", _dl(rows) + _figs(figures, [
        ("manhattan", "Manhattan (lines at 5e-8 and 1e-5)"), ("qq", "QQ with λGC"), ("pvalue_hist", "P-value histogram"),
        ("beta_hist", "BETA histogram"), ("eaf_hist", "EAF histogram")]), "qc")


def _ld(ld: dict[str, Any]) -> str:
    if not ld.get("available"):
        return f'<h3>Lead LD</h3><p class="note">{e(ld.get("reason"))}; lead independence beyond the clump window is not assessed.</p>'
    order = ld["matrix"]["order"]
    head = "".join(f"<th>{e(x)}</th>" for x in order)
    body = "".join(f"<tr><th>{e(a)}</th>" + "".join(
        '<td class="heat" style="background:#fff;color:#1d2433">—</td>' if a == b else _heat(v) for b, v in zip(order, row)) + "</tr>"
        for a, row in zip(order, ld["matrix"]["rows"]))
    matrix = f'<div class="tablewrap"><table><thead><tr><th>r2</th>{head}</tr></thead><tbody>{body}</tbody></table></div>'
    above = "".join(f"<li><code>{e(p['rsid_a'])}</code>–<code>{e(p['rsid_b'])}</code>: r2 {e(p['r2'])}, "
                    f"{_num(p['distance_bp'])} bp apart{' (within clump kb)' if p['within_clump_kb'] else ' (beyond clump kb)'}</li>"
                    for p in ld["pairs_above"])
    merged = _table(["Merged locus", "Index lead", "Span", "Member leads", "Linking pairs (r2)"], [
        [e(m["merged_locus_id"]), f"<code>{e(m['index_lead'])}</code>",
         e(f"{m['chromosome']}:{m['span_bp'][0]:,}–{m['span_bp'][1]:,}"),
         e(", ".join(f"{x['locus_id']} {x['rsid']}" for x in m["member_leads"])),
         e(", ".join(f"{l['rsid_a']}–{l['rsid_b']} ({l['r2']:.3f})" for l in m["linking_pairs"]) or "—")]
        for m in ld["merged_loci"]])
    s = ld.get("sensitivity")
    sensitivity = "" if not s else (
        f'<div class="callout"><b>{e(s["label"])}</b>: clumping kb {e(s["clumping"]["kb"])} with the same p1/p2/r2 '
        f'(gwas-postgwas <code>{e(s["postgwas_commit"][:7])}</code>) gives {len(s["leads"])} leads ('
        + e(", ".join(l["rsid"] for l in s["leads"])) + f'); lead independence {badge("PASS" if s["independence_passed"] else "FAILED")} '
        f'(max r2 {e(s["max_r2"])}); {e(s["merged_loci"])} merged loci.</div>')
    return (f"<h3>Lead LD (post-run recheck)</h3><p class=\"note\"><code>{e(ld['command'])}</code> · all pairs, any "
            f"distance · bold &gt; {e(ld['merge_threshold'])} · recheck SHA256 {_hash(ld['sha256'])}</p>" + matrix
            + f"<p>Independence (all pairs r2 &lt; {e(ld['threshold_r2'])}): {badge('PASS' if ld['passed'] else 'FAILED')} "
            f"max r2 {e(ld['max_r2'])}</p>" + (f"<ul>{above}</ul>" if above else "")
            + f"<h3>Merged loci (reporting step, <code>{e(ld['merge_policy'])}</code>)</h3>"
            + '<p class="note">Leads with r2 &gt; threshold at any distance merged by single linkage; the primary '
            "clumping output is unchanged.</p>" + merged + sensitivity)


def _postgwas(report: PipelineReportV1) -> str:
    p = report.postgwas
    if not p.get("available"):
        return _section("Post-GWAS", '<p class="note">No post-GWAS result in this run.</p>', "postgwas")
    vep = p["vep"]
    clumping = p.get("clumping") or {}
    rows = [("Status", f"{e(p['status'])} · {e(p['genome_build'])} · ancestry {e(p['ancestry'])}"),
            ("LD panel", f"<code>{e(p['ld_reference_panel'])}</code>"),
            ("Clumping", e(", ".join(f"{k} {v}" for k, v in clumping.items()) or None)),
            ("PLINK", f"{e(p['plink_version'])} <span class=\"note\">(from {e(p['plink_version_source'])})</span>"),
            ("Gene mapping", e(", ".join(f"{k} {v}" for k, v in p["gene_mapping"].items()) or None)),
            ("VEP", f"{badge(vep.get('status'))} {e(vep.get('reason') or '')}"),
            ("Operations completed", e(", ".join(p["operations_completed"])))]
    merged_of = {m["locus_id"]: locus["merged_locus_id"] for locus in (p["ld"].get("merged_loci") or [])
                 for m in locus["member_leads"]}
    leads = _table(["Locus", "Merged", "Lead rsID", "Position", "p (H2)", "beta", "Clump size"], [
        [e(l["locus_id"]), e(merged_of.get(l["locus_id"], "—")), f"<code>{e(l['rsid'])}</code>",
         e(f"{l['chromosome']}:{l['position']}"), e(l["h2_p"]), e(l["beta"]), f'<span class="num">{_num(l["clump_size"])}</span>']
        for l in p["leads"]])
    genes = _table(["Locus", "Merged", "Gene", "Biotype", "Distance (bp)", "Evidence"], [
        [e(locus), e(merged_of.get(locus, "—")), f"<code>{e(g['gene_symbol'])}</code>",
         ("<strong>protein_coding</strong>" if g["biotype"] == "protein_coding" else e(g["biotype"])),
         _num(g["distance_bp"]), e("/".join(g["methods"]))]
        for locus, entries in p["genes_per_locus"].items() for g in entries])
    ranking = _table(["Rank", "Gene", "Biotype", "Evidence tier"], [
        [e(r["rank"]), f"<code>{e(r['gene_symbol'])}</code>", e(r["biotype"]), e(r["evidence_tier"])] for r in p["gene_ranking"]])
    return _section("Post-GWAS", _dl(rows) + "<h3>Clump leads (primary)</h3>" + leads + _ld(p["ld"])
                    + "<h3>Genes per locus (protein-coding first, then distance)</h3>" + genes
                    + "<h3>Deterministic gene ranking</h3>" + ranking, "postgwas")


def _literature(report: PipelineReportV1) -> str:
    lit = report.literature
    targets = _table(["Selection", "Gene", "Tool rank", "Biotype", "Evidence tier"], [
        [e(t.get("rank")), f"<code>{e(t.get('gene'))}</code>", e(t.get("tool_rank")),
         f'{e(t.get("biotype"))} <span class="note">({e(t.get("biotype_source"))})</span>', e(t.get("evidence_tier"))]
        for t in lit["selected_targets"]]) if lit["selected_targets"] else \
        '<p class="note">No targets selected.</p>'
    papers = _table(["Evidence ID", "Title", "Year", "Targets", "Sources", "Links"], [
        [f"<code>{e(x['evidence_id'])}</code>", e(x["title"]), e(x["year"]), e(", ".join(x["targets"])),
         e(", ".join(x["sources"])),
         " · ".join(f'<a href="{e(url)}" rel="noopener noreferrer">{e(label)}</a>' for label, url in x["links"].items())
         or '<span class="note">no validated identifier</span>']
        for x in lit["papers"]]) if lit["papers"] else '<p class="note">No literature retrieved in this run.</p>'
    queries = _table(["Target", "Source", "Query", "Results", "Error"], [
        [f"<code>{e(q['target'])}</code>", e(q["source"]), e(q["query"]), _num(q["results"]), e(q["error"] or "")]
        for q in lit["queries"]]) if lit["queries"] else ""
    return _section("Literature", _dl([("Selection policy", f"<code>{e(lit['selection_policy'])}</code>"),
                                       ("Selection reason", e(lit["selection_reason"]))])
                    + "<h3>Targets</h3>" + targets + "<h3>Retrieved papers (identifiers from this run's bundle only)</h3>"
                    + papers + ("<h3>Queries</h3>" + queries if queries else "")
                    + f'<p class="statement">{e(lit["statement"])}</p>', "literature")


def _decisions(report: PipelineReportV1) -> str:
    rows = []
    for d in report.decisions:
        latency = None if d["llm_latency_ms"] is None else f"{d['llm_latency_ms'] / 1000:.2f}"
        rows.append([e(d["sequence"]), e(d["proposed_by"]), f"<code>{e(d['action'])}</code>",
                     f"{badge(d['guardrail'])} <code>{e(d['rule_id'])}</code>", badge(d["result"]),
                     e(latency), e(d["input_tokens"]), e(d["output_tokens"]),
                     e(None if d["tool_seconds"] is None else f"{d['tool_seconds']:.2f}"),
                     "<br>".join(_hash(x[:12]) for x in d["model_digests"]) or "n/a"])
    llm = [d["llm_latency_ms"] for d in report.decisions if d["llm_latency_ms"] is not None]
    tools = [d["tool_seconds"] for d in report.decisions if d["tool_seconds"] is not None]
    tokens = [(d["input_tokens"] or 0, d["output_tokens"] or 0) for d in report.decisions]
    totals = (f'<p class="note">Totals: LLM latency {sum(llm) / 1000:.2f} s over {len(llm)} calls; tool time '
              f"{sum(tools):.2f} s; tokens in {sum(t[0] for t in tokens):,} / out {sum(t[1] for t in tokens):,}. "
              "Model-stated reasons are kept in the decision log only and are not rendered.</p>")
    return _section("Decisions", _table(
        ["Step", "Proposed by", "Action", "Guardrail", "Result", "LLM s", "Tokens in", "Tokens out", "Tool s",
         "Model digest"], rows) + totals, "decisions")


def _provenance(report: PipelineReportV1) -> str:
    pv = report.provenance
    inp = pv.get("input") or {}
    machine = pv.get("machine") or {}
    tools = _table(["Tool", "Version", "Commit", "Repository"], [
        [f"<code>{e(t['name'])}</code>", e(t["version"]), _hash(t["git_commit"]), e(t["repository"])] for t in pv["tools"]])
    models = _table(["Provider", "Model", "Endpoint", "Prompt", "Parameters", "Digest(s)"], [
        [e(m["provider"]), f"<code>{e(m['model'])}</code>", e(m["endpoint_classification"]), e(m["prompt_version"]),
         e(", ".join(f"{k} {v}" for k, v in (m.get("parameters") or {}).items())),
         "<br>".join(_hash(d) for d in m["digests"]) or "n/a"] for m in pv["models"]])
    repos = _table(["Repository", "Commit", "Dirty"], [
        [e(g["repository"]), _hash(g["commit"]), e(g["dirty"])] for g in pv["git_repositories"]])
    references = _table(["Reference", "Version", "Build", "Artifacts (role: SHA256)"], [
        [f"<code>{e(r['reference_id'])}</code>", e(r["version"]), e(r["genome_build"]),
         "<br>".join(f"{e(a['role'])}: {_hash(a['sha256'])}" for a in r["artifacts"])] for r in pv["references"]])
    checks = pv["checksums"]
    consumed = _table(["Run file read by this report", "SHA256 (matched SHA256SUMS)"], [
        [f"<code>{e(f['path'])}</code>", _hash(f["sha256"])] for f in checks["files_consumed"]])
    external = _table(["External input", "Identity", "SHA256 (verified)"], [
        [e(x["kind"]), f"<code>{e(x['reference_id'])}</code>", _hash(x["sha256"])] for x in pv["external_inputs"]]) \
        if pv["external_inputs"] else '<p class="note">none</p>'
    machine_rows = [(k, e(v)) for k, v in machine.items() if k != "schema_version"]
    return _section("Provenance", _dl([
        ("Input", f"<code>{e(inp.get('filename'))}</code> · {_hash(inp.get('sha256'))}"),
        ("Run manifest", e(pv.get("run_manifest_schema"))),
        ("Run window (UTC)", e(f"{pv.get('created_at')} → {pv.get('completed_at')}")),
        ("SHA256SUMS", f"{_hash(checks['sha256sums_sha256'])} · {e(checks['files_listed'])} files listed"),
    ]) + "<h3>Tools</h3>" + tools + "<h3>Models</h3>" + models + "<h3>Repositories</h3>" + repos
        + f"<h3>Machine ({e(machine.get('schema_version'))})</h3>" + (_dl(machine_rows) if machine_rows else "n/a")
        + "<h3>References</h3>" + references + "<h3>External inputs</h3>" + external
        + "<h3>Checksums</h3>" + consumed, "provenance")


def render_pipeline_html(report: PipelineReportV1, figures: dict[str, str]) -> str:
    """Complete standalone page for one pipeline report."""
    supervisor = render_sections(report.supervisor_report)
    limitations = "".join(f"<li><b>{e(x['source'])}:</b> {e(x['text'])}</li>" for x in report.limitations)
    ai = report.ai_interpretation
    body = "".join([
        _header(report), supervisor["overview"], _build(report, figures), _harmonisation(report, figures),
        _qc(report, figures), _postgwas(report), _literature(report), _decisions(report), supervisor["review"],
        _provenance(report), _section("Limitations", f"<ul>{limitations}</ul>", "limitations"),
        _section("AI interpretation — not implemented",
                 f'<div class="reserved">{badge(ai["status"])} {e(ai["text"])}</div>', "ai-interpretation"),
        f"<footer>Deterministic presentation of <code>{e(report.schema_version)}</code> for run "
        f"<code>{e(report.run_id)}</code>, generated {e(report.generated_at.isoformat())}. "
        "No scientific value is computed by this page.</footer>",
    ])
    return page(f"GWAS Pipeline Report — {report.run_id}", body, _EXTRA_CSS)
