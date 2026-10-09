"""SYNTHETIC validation report: the Supervisor's truth-blind report plus post-run truth evaluation.

`SyntheticValidationReportV1` embeds the Supervisor's `SupervisorReportV1` (verified by SHA256) and adds
the evaluation-only material (truth metrics, examples, plots, live-retrieval details). Markdown and HTML
are pure presentations of the contract (HTML additionally receives the verified SVG plot text).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ContractModel
from gwas_agentic_ai.contracts.supervisor import SupervisorReportV1
from gwas_agentic_ai.supervisor.report_html import _dl, _hash, _section, _table, badge, e, page, render_sections

SYNTHETIC_BANNER = "SYNTHETIC VALIDATION RUN — NOT REAL BIOLOGICAL DATA"
LIVE_STATEMENT = ("Live literature retrieval validates retrieval and provenance behaviour only. It does not validate "
                  "biological relevance, semantic claim support, evidence quality or causality.")
SYNTHETIC_LIMITATIONS = [
    "All summary statistics are synthetic (fixed-seed generator); only the variant sites, alleles, rsIDs and "
    "reference sequences are real GRCh37 reference facts. This is software/orchestration validation, not "
    "biological validation.",
    "The LD panel, gene intervals and VEP-format annotations are SYNTHETIC; VEP was not executed. Post-GWAS "
    "loci, gene mapping and ranking therefore describe synthetic structure only.",
    "Truth expectations come from the documented harmoniser semantics and reference facts, fixed and hashed "
    "before any tool ran; agreement shows conformance to those semantics on planted cases, not general correctness.",
    "Liftover-failure cases were not planted (no independent reference-backed failure sites).",
]


class PlotRecordV1(ContractModel):
    schema_version: str = "synthetic_plot_record.v1"
    plot_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    artifact: ArtifactRefV1
    source_artifact_id: str = Field(min_length=1)
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    filter_rule: str = Field(min_length=1)
    values_plotted: int = Field(ge=0)


class SyntheticValidationReportV1(ContractModel):
    schema_version: str = "synthetic_validation_report.v1"
    label: str = SYNTHETIC_BANNER
    run_id: str = Field(min_length=1)
    generated_at: datetime
    supervisor_report: SupervisorReportV1
    supervisor_report_artifact: ArtifactRefV1
    dataset: dict[str, Any]
    truth: dict[str, Any]
    truth_validation: dict[str, Any]
    row_level_artifact: ArtifactRefV1
    examples: list[dict[str, Any]] = Field(default_factory=list)
    plots: list[PlotRecordV1] = Field(default_factory=list)
    synthetic_references: dict[str, Any] = Field(default_factory=dict)
    literature_live: dict[str, Any] = Field(default_factory=dict)
    guardrails: dict[str, Any] = Field(default_factory=dict)
    provenance: dict[str, Any] = Field(default_factory=dict)
    limitations: list[str] = Field(min_length=1)


_EXTRA_CSS = (
    ".banner.synthetic{border-color:#5b2a86;background:#efe6f7;color:#3d1a5c;font-size:16px}"
    "@media (prefers-color-scheme:dark){.banner.synthetic{background:#2c1d3a;color:#e2c9f7;border-color:#c9a6ea}}"
    "figure{margin:12px 0}figcaption{color:var(--muted);font-size:12px;margin-top:4px}"
    ".ex{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px}"
    ".ex div{border:1px solid var(--line);border-radius:8px;padding:8px 10px;font-size:13px}"
)


def _metrics_table(validation: dict[str, Any]) -> str:
    rows = [[e(c["category"]), e(c["tested"]), e(c["correct"]), e(c["incorrect"]),
             badge("PASS" if c["tested"] and not c["incorrect"] else ("NOT RUN" if not c["tested"] else "FAILED")),
             e(", ".join(c["failing_cases"][:12]) + (" …" if len(c["failing_cases"]) > 12 else ""))]
            for c in validation["categories"]]
    return _table(["Validation category", "Tested", "Correct", "Incorrect", "Result", "Failing cases"], rows)


def _example(ex: dict[str, Any]) -> str:
    def line(values: dict[str, Any]) -> str:
        return e(f"EA={values['EA']} OA={values['OA']} beta={values['beta']} OR={values['OR']} EAF={values['EAF']}")
    return (
        f'<div><b>{e(ex["category"])}</b> <code>{e(ex["case_id"])}</code> {badge(ex["result"])}<br>'
        f"<b>Input:</b> {line(ex['input'])}<br>"
        f"<b>Output:</b> {line(ex['observed'])}<br><span class=\"note\">{e(ex['observed']['status'])} · "
        f"{e(ex['observed']['disposition'])}</span><br>"
        f"<b>Expected:</b> {line(ex['expected'])}<br><span class=\"note\">{e(ex['expected']['status'])} · "
        f"{e(ex['expected']['disposition'])}</span></div>"
    )


def render_synthetic_html(report: SyntheticValidationReportV1, svgs: dict[str, str]) -> str:
    """Standalone HTML (sections A–T). `svgs` maps plot_id to the verified SVG text of each plot artifact."""
    sup = render_sections(report.supervisor_report)
    s = report.supervisor_report
    d, tv, lit, g = report.dataset, report.truth_validation, report.literature_live, report.guardrails

    a = (
        "<header><h1>GWAS Agentic AI — Synthetic Validation Report</h1>"
        f'<div class="banner synthetic" role="alert">{e(SYNTHETIC_BANNER)}</div>'
        f'<p class="sub">Run <code>{e(report.run_id)}</code> · generated {e(report.generated_at.isoformat())}</p>'
        '<div class="meta">'
        f"<div><span>Final workflow status</span>{badge(s.stage.value)}</div>"
        f"<div><span>Termination reason</span>{e(s.termination_reason.value if s.termination_reason else 'not terminated')}</div>"
        f"<div><span>Tool execution mode</span>{badge(s.execution_mode.value)} (synthetic data)</div>"
        f"<div><span>Decision provider</span>{e(s.provider.get('provider'))}</div>"
        f"<div><span>Variants</span>{e(d.get('variants'))}</div>"
        f"<div><span>Planted truth rows</span>{e(report.truth.get('rows'))}</div>"
        f"<div><span>Supervisor steps</span>{e(s.step)}</div>"
        "</div></header>"
    )
    a = _section("A. Run overview", a, "a")
    b = sup["overview"].replace("<h2>Workflow overview</h2>", "<h2>B. Workflow</h2>", 1)
    c = _section("C. Input summary", _dl([
        ("Label", e(d.get("label"))),
        ("Synthetic input", f"<code>{e(d['input_artifact']['path'])}</code><br>{_hash(d['input_artifact']['sha256'])}"),
        ("Variants / planted rows", e(f"{d.get('variants')} / {d.get('planted_rows')}")),
        ("Generator", e(f"version {d.get('generator_version')}, seed {d.get('seed')}")),
        ("Signal windows / GWS input rows", e(f"{d.get('signal_windows')} / {d.get('genome_wide_significant_input_rows')}")),
        ("Reference sites", e(d.get("sites_note"))),
        ("Omitted planted categories", e(d.get("exclusion_cases_omitted") or "none")),
    ]) + sup["input"].replace("<section", "<div").replace("</section>", "</div>").replace("<h2>Input</h2>", ""), "c")
    dd = sup["build"].replace("<h2>Genome build</h2>", "<h2>D. Genome-build result</h2>", 1)
    ee = sup["harmonisation"].replace("<h2>Harmonisation</h2>", "<h2>E. Harmonisation summary</h2>", 1)
    f = _section("F. Truth-set validation", _dl([
        ("Truth set", f"<code>{e(report.truth['path'])}</code><br>{_hash(report.truth['sha256'])}"),
        ("Fixed before tools ran", e(report.truth.get("written_at"))),
        ("Truth unchanged since then", badge("PASS" if report.truth.get("unchanged") else "FAILED")),
        ("Withheld from Supervisor/tools", badge("PASS" if report.truth.get("isolation_verified") else "FAILED")),
        ("Planted rows / cases", e(f"{tv['total_planted_rows']} / {tv['total_planted_cases']}")),
        ("Individual checks", e(f"{tv['checks_total']} ({tv['checks_failed']} failed)")),
        ("Row-level table", f"<code>{e(report.row_level_artifact.artifact_id)}</code><br>{_hash(report.row_level_artifact.sha256)}"),
    ]) + _metrics_table(tv) + '<p class="note">Each category is scored separately; there is no combined accuracy score.</p>'
        + "<h2>Post-hoc diagnostics</h2>" + _table(["Diagnostic (post hoc)", "Rule", "Within", "Tested", "Max |Δ|", "Note"], [
            [e(x["name"]), e(x["rule"]), e(x["within"]), e(x["tested"]), e(f"{x['max_abs_deviation']:.3g}"),
             e(x["note"] + " " + (report.truth_validation.get("eaf_root_cause") or ""))] for x in tv.get("diagnostics", [])])
        + _table(["Planted category", "Rows", "All checks pass"], [
            [e(k), e(v["rows"]), e(v["all_checks_pass"])] for k, v in tv["by_planted_category"].items()]), "f")
    gsec = _section("G. Before/after transformation examples",
                    '<div class="ex">' + "".join(_example(x) for x in report.examples) + "</div>"
                    + '<p class="note">Only rows present in both the truth set and the generated H1 output are shown.</p>', "g")
    figures = {}
    for plot in report.plots:
        figures[plot.plot_id] = (
            f"<figure>{svgs.get(plot.plot_id, '')}<figcaption>{e(plot.title)} — source "
            f"<code>{e(plot.source_artifact_id)}</code> ({_hash(plot.source_sha256)}); filter: {e(plot.filter_rule)}; "
            f"values plotted: {e(plot.values_plotted)}; plot file <code>{e(plot.artifact.artifact_id)}</code> "
            f"{_hash(plot.artifact.sha256)}</figcaption></figure>"
        )
    plot_sections = "".join(
        _section(title, figures.get(pid, '<p class="note">Not produced.</p>'), sid) for title, pid, sid in (
            ("H. Manhattan plot", "manhattan", "h"), ("I. QQ plot", "qq", "i"),
            ("J. P-value distribution", "pvalue_hist", "j"), ("K. BETA distribution", "beta_hist", "k"),
            ("L. EAF distribution", "eaf_hist", "l"),
            ("M. Harmonisation status", "qc_status", "m"),
        )
    ) + (_section("M2. Reference-alignment status", figures["alignment_status"], "m2") if "alignment_status" in figures else "")
    n = sup["postgwas"].replace("<h2>Post-GWAS</h2>", "<h2>N. Post-GWAS summary</h2>", 1)
    n += _section("N2. Synthetic post-GWAS references", _dl([
        (k, e(v)) for k, v in report.synthetic_references.items()]) + (figures.get("top_genes", "")), "n2")
    o = _section("O. Literature evidence (live retrieval)", _dl([
        ("EvidencePort implementation", badge(lit.get("evidence_port"))),
        ("Retrieval", e(lit.get("retrieval"))), ("PubMed", e(lit.get("pubmed"))), ("Europe PMC", e(lit.get("europe_pmc"))),
        ("Retrieval timestamp", e(lit.get("retrieval_timestamp"))),
        ("Retriever", e(lit.get("retriever"))),
        ("Results (PubMed / Europe PMC)", e(f"{lit.get('pubmed_results')} / {lit.get('europe_pmc_results')}")),
        ("Unique evidence items", e(lit.get("unique_evidence_items"))),
        ("EvidenceBundleV2", f"<code>{e(lit.get('bundle_artifact_id'))}</code><br>{_hash(lit.get('bundle_sha256'))}"),
        ("Network hosts contacted", "<br>".join(e(h) for h in lit.get("network_hosts", []))),
        ("Data sent externally", e(lit.get("data_sent"))),
        ("Result note", e(lit.get("result_note"))),
    ]) + _table(["Query string actually sent", "Source", "Results", "Error"], [
        [f"<code>{e(q['query'])}</code>", e(q["source"]), e(q["results"]), e(q["error"] or "")] for q in lit.get("queries", [])
    ]) + f'<p class="statement">{e(LIVE_STATEMENT)}</p>', "o")
    p = sup["decisions"].replace("<h2>Supervisor decisions</h2>", "<h2>P. Supervisor decisions</h2>", 1)
    q = _section("Q. Guardrails", _dl([
        ("Policy", f"<code>{e(g.get('policy'))}</code>"),
        ("Verdicts", e(", ".join(f"{k}: {v}" for k, v in g.get("verdicts", {}).items()))),
        ("Rules triggered (non-ALLOW)", e(", ".join(g.get("non_allow_rules", [])) or "none")),
        ("Provider", e(g.get("provider_note"))),
    ]) + _table(["Rule", "Check", "Verdict on failure"], [[f"<code>{e(r)}</code>", e(c), e(v)] for r, c, v in g.get("rules", [])]), "q")
    r = sup["review"].replace("<h2>Human review</h2>", "<h2>R. Human review</h2>", 1)
    pv = report.provenance
    sprov = sup["provenance"].replace("<h2>Provenance &amp; reproducibility</h2>", "<h2>S. Provenance and hashes</h2>", 1)
    sprov += _section("S2. Synthetic validation provenance", _dl([
        ("Supervisor report", f"<code>{e(report.supervisor_report_artifact.artifact_id)}</code><br>{_hash(report.supervisor_report_artifact.sha256)}"),
        ("Supervisor run directory", f"<code>{e(pv.get('run_dir'))}</code>"),
        ("Run checksum verification (SHA256SUMS)", badge("PASS" if pv.get("run_checksums_ok") else "FAILED")),
        ("Decision-log hash chain", badge("PASS" if pv.get("chain_ok") else "FAILED")),
        ("Top-level checksum manifest", e(pv.get("top_level_checksums"))),
    ]), "s2")
    t = _section("T. Limitations", "<ul>" + "".join(f"<li>{e(x)}</li>" for x in report.limitations) + "</ul>", "t")
    body = a + b + c + dd + ee + f + gsec + plot_sections + n + o + p + q + r + sprov + t + (
        f"<footer>{e(SYNTHETIC_BANNER)} · deterministic presentation of <code>{e(report.schema_version)}</code>.</footer>")
    return page(f"Synthetic Validation — {report.run_id}", body, _EXTRA_CSS)


def render_synthetic_markdown(report: SyntheticValidationReportV1) -> str:
    s, tv, lit = report.supervisor_report, report.truth_validation, report.literature_live
    h, b = s.harmonisation, s.build
    lines = [
        f"# Synthetic Validation Report — {report.run_id}", "", f"> **{SYNTHETIC_BANNER}**", "",
        f"- Generated: {report.generated_at.isoformat()}",
        f"- Final status: {s.stage.value} ({s.termination_reason.value if s.termination_reason else 'not terminated'}); "
        f"steps {s.step}; tool execution mode {s.execution_mode.value} on synthetic data; provider {s.provider.get('provider')}",
        f"- Variants: {report.dataset.get('variants')}; planted rows: {report.truth.get('rows')}; seed {report.dataset.get('seed')}",
        f"- Build: {b.get('status')} {b.get('genome_build')} ({b.get('confidence')}), gate {b['gate']['status']}",
        f"- Harmonisation: H1 {h.get('h1_rows')} rows; H2 {h.get('h2_rows')}; excluded {h.get('excluded_rows')}; "
        f"review {h.get('review_rows')}; DL-003 review {(h.get('dl003_drop_gate') or {}).get('requires_review')}; "
        f"DL-005 review {(h.get('dl005_reference_mismatch_gate') or {}).get('requires_review')}",
        "", "## Truth-set validation (separate categories; no combined score)", "",
        "| Category | Tested | Correct | Incorrect |", "|---|---|---|---|",
        *[f"| {c['category']} | {c['tested']} | {c['correct']} | {c['incorrect']} |" for c in tv["categories"]],
        "", "Post-hoc diagnostics (reported separately; they never replace a pre-specified check):", "",
        *[f"- {x['name']}: {x['within']}/{x['tested']} within rule ({x['rule']}); max |Δ| {x['max_abs_deviation']:.3g}"
          for x in tv.get("diagnostics", [])],
        *([f"- Root cause: {tv['eaf_root_cause']}"] if tv.get("eaf_root_cause") else []),
        "", f"Truth set `{report.truth['path']}` SHA256 {report.truth['sha256']}; unchanged: {report.truth.get('unchanged')}; "
        f"withheld from Supervisor/tools: {report.truth.get('isolation_verified')}.", "",
        "## Transformation examples", "",
        *[f"- **{x['category']}** ({x['case_id']}, {x['result']}): input EA={x['input']['EA']} OA={x['input']['OA']} "
          f"beta={x['input']['beta']} EAF={x['input']['EAF']} → output EA={x['observed']['EA']} OA={x['observed']['OA']} "
          f"beta={x['observed']['beta']} EAF={x['observed']['EAF']}; expected EA={x['expected']['EA']} "
          f"OA={x['expected']['OA']} beta={x['expected']['beta']} EAF={x['expected']['EAF']}" for x in report.examples],
        "", "## Plots", "",
        *[f"- {p.title}: `{p.artifact.artifact_id}` (SHA256 {p.artifact.sha256}); source `{p.source_artifact_id}`; "
          f"filter: {p.filter_rule}; values {p.values_plotted}" for p in report.plots],
        "", "## Literature evidence (live)", "",
        f"- EvidencePort {lit.get('evidence_port')}; retrieval {lit.get('retrieval')}; PubMed {lit.get('pubmed')}; "
        f"Europe PMC {lit.get('europe_pmc')}; timestamp {lit.get('retrieval_timestamp')}; retriever {lit.get('retriever')}",
        f"- Results PubMed {lit.get('pubmed_results')}, Europe PMC {lit.get('europe_pmc_results')}; unique "
        f"{lit.get('unique_evidence_items')}; bundle {lit.get('bundle_artifact_id')} SHA256 {lit.get('bundle_sha256')}",
        f"- Hosts: {', '.join(lit.get('network_hosts', []))}",
        f"- Data sent: {lit.get('data_sent')}", f"- {lit.get('result_note')}",
        *[f"- Query sent ({q['source']}): `{q['query']}` → {q['results']}" for q in lit.get("queries", [])],
        f"- {LIVE_STATEMENT}", "", "## Supervisor decisions", "",
        "| Step | Proposed by | Action | Guardrail | Rule | Result |", "|---|---|---|---|---|---|",
        *[f"| {x['sequence']} | {x['proposed_by']} | {x['action']} | {x['guardrail']} | {x['rule_id']} | {x['result']} |"
          for x in s.decisions],
        "", f"Human review events: {s.human_review['events']}.", "", "## Provenance", "",
        f"- Supervisor report `{report.supervisor_report_artifact.artifact_id}` SHA256 {report.supervisor_report_artifact.sha256}",
        f"- Run SHA256SUMS verified: {report.provenance.get('run_checksums_ok')}; decision-log chain: {report.provenance.get('chain_ok')}",
        "", "## Limitations", "", *[f"- {x}" for x in report.limitations], "",
    ]
    return "\n".join(lines)
