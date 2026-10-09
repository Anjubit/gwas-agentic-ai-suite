"""Standalone HTML presentation of SupervisorReportV1.

`render_html` is a pure function of the report contract: it reads no files, computes no scientific
values, loads nothing from the network (inline CSS, no JavaScript), and HTML-escapes every dynamic
string. Model-written text is never part of the report contract, so it cannot reach the page.
"""

from __future__ import annotations

from html import escape
from typing import Any

from gwas_agentic_ai.contracts.supervisor import ExecutionMode, SupervisorReportV1

from .report import FIXTURE_WARNING, gate_status

_BADGE_CLASS = {
    "PASS": "ok", "PASSED": "ok", "ALLOW": "ok", "REGISTERED": "ok", "COMPLETED": "ok", "REAL": "ok",
    "REVIEW": "warn", "HUMAN_REVIEW": "warn", "AWAITING_HUMAN_REVIEW": "warn", "FIXTURE": "warn", "MOCK": "warn",
    "BLOCKED": "bad", "BLOCK": "bad", "INCONSISTENT": "bad", "STOP": "bad", "FAILED": "bad", "STOPPED_BY_POLICY": "bad",
    "STOPPED_BY_AGENT": "bad", "STOPPED_BY_REVIEWER": "bad",
}

_CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1d2433;--muted:#5b6475;--line:#dde1e8;--accent:#1f4e79;
--ok-bg:#e3f2e8;--ok-ink:#1b5e33;--warn-bg:#fff3d6;--warn-ink:#7a5200;--bad-bg:#fbe3e3;--bad-ink:#8a1c1c;
--neutral-bg:#eceff3;--neutral-ink:#3c4454}
@media (prefers-color-scheme:dark){:root{--bg:#14171c;--card:#1c2027;--ink:#e6e9ee;--muted:#a3abb8;--line:#2e343e;
--accent:#8fb8e0;--ok-bg:#183323;--ok-ink:#9fdcb3;--warn-bg:#3a2e12;--warn-ink:#f2cf7a;--bad-bg:#3c1b1b;
--bad-ink:#f2a8a8;--neutral-bg:#2a3039;--neutral-ink:#c9d0db}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",
Helvetica,Arial,sans-serif}
main{max-width:1120px;margin:0 auto;padding:24px 16px 48px}
h1{font-size:26px;margin:0 0 4px;color:var(--accent)}h2{font-size:18px;margin:0 0 12px;color:var(--accent)}
.sub{color:var(--muted);margin:0}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin:16px 0}
.banner{border:2px solid var(--warn-ink);background:var(--warn-bg);color:var(--warn-ink);font-weight:700;
padding:12px 16px;border-radius:8px;margin:14px 0;letter-spacing:.02em}
.banner.real{border-color:var(--ok-ink);background:var(--ok-bg);color:var(--ok-ink)}
.meta{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px 18px;margin-top:12px}
.meta div span{display:block;color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.badge{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:700;
letter-spacing:.03em;border:1px solid transparent;white-space:nowrap}
.badge.ok{background:var(--ok-bg);color:var(--ok-ink);border-color:var(--ok-ink)}
.badge.warn{background:var(--warn-bg);color:var(--warn-ink);border-color:var(--warn-ink)}
.badge.bad{background:var(--bad-bg);color:var(--bad-ink);border-color:var(--bad-ink)}
.badge.neutral{background:var(--neutral-bg);color:var(--neutral-ink);border-color:var(--line)}
.warnline{display:block;margin-top:4px;color:var(--bad-ink);font-weight:600}
.flow{display:flex;flex-wrap:wrap;align-items:stretch;gap:6px}
.step{flex:1 1 120px;border:1px solid var(--line);border-radius:8px;padding:10px;text-align:center;min-width:110px}
.step b{display:block;font-size:13px;margin-bottom:6px}
.arrow{align-self:center;color:var(--muted)}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:0 24px}
dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 14px;margin:0}dt{color:var(--muted)}dd{margin:0}
.tablewrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{color:var(--muted);font-weight:600;background:var(--bg)}
code,.hash{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;word-break:break-all}
.note{color:var(--muted);font-size:13px}
.statement{border-left:4px solid var(--warn-ink);padding:8px 12px;background:var(--warn-bg);color:var(--warn-ink);
border-radius:4px;margin-top:12px}
ul{margin:6px 0;padding-left:20px}
footer{color:var(--muted);font-size:12px;margin-top:24px}
@media print{body{background:#fff}.card{break-inside:avoid}}
"""


def e(value: Any) -> str:
    """Escape any dynamic value for HTML text or attribute context."""
    return escape("n/a" if value is None else str(value), quote=True)


def badge(status: Any) -> str:
    text = "NOT RUN" if status is None else str(status)
    css = _BADGE_CLASS.get(text.split(":")[0].split(" ")[0], "neutral")
    return f'<span class="badge {css}">{e(text)}</span>'


def _dl(rows: list[tuple[str, str]]) -> str:
    return "<dl>" + "".join(f"<dt>{e(k)}</dt><dd>{v}</dd>" for k, v in rows) + "</dl>"


def _hash(value: Any) -> str:
    return f'<span class="hash">{e(value)}</span>'


def _artifact(identity: dict[str, Any] | None) -> str:
    if not identity:
        return '<span class="note">not produced</span>'
    return f"<code>{e(identity.get('artifact_id'))}</code><br>{_hash(identity.get('sha256'))}"


def _table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{e(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<div class="tablewrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def _tool(tool: dict[str, Any] | None) -> str:
    if not tool:
        return "n/a"
    commit = tool.get("git_commit")
    return e(f"{tool.get('name')} {tool.get('version')}") + (f" <code>{e(commit[:12])}</code>" if commit else "")


def _section(title: str, body: str, section_id: str) -> str:
    return f'<section class="card" id="{e(section_id)}"><h2>{e(title)}</h2>{body}</section>'


SECTION_ORDER = ("header", "overview", "input", "build", "harmonisation", "postgwas", "literature", "decisions",
                 "review", "provenance", "modes", "limitations", "footer")


def page(title: str, body: str, extra_css: str = "") -> str:
    """Standalone HTML document: inline CSS only, no scripts, no external resources."""
    return (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{e(title)}</title><style>{_CSS}{extra_css}</style></head><body><main>"
        + body + "</main></body></html>\n"
    )


def render_html(report: SupervisorReportV1) -> str:
    """Complete standalone page for one Supervisor report."""
    sections = render_sections(report)
    return page(f"GWAS Agentic AI Run Report — {report.run_id}", "".join(sections[name] for name in SECTION_ORDER))


def render_sections(report: SupervisorReportV1) -> dict[str, str]:
    """Each report section as escaped HTML, keyed by name (pure function of the report)."""
    modes = report.tool_execution_modes
    real = report.execution_mode == ExecutionMode.REAL
    banner = (
        '<div class="banner real">Declared execution mode: REAL — all registered scientific tools were declared '
        "as real implementations.</div>"
        if real
        else f'<div class="banner" role="alert">{e(FIXTURE_WARNING)} '
             f"(execution mode: {e(report.execution_mode.value)})</div>"
    )
    header = (
        "<header><h1>GWAS Agentic AI Run Report</h1>"
        f'<p class="sub">Run <code>{e(report.run_id)}</code> · {e(report.report_kind)} report</p>'
        f"{banner}"
        '<div class="meta">'
        f"<div><span>Run ID</span><code>{e(report.run_id)}</code></div>"
        f"<div><span>Generated (UTC)</span>{e(report.generated_at.isoformat())}</div>"
        f"<div><span>Final workflow status</span>{badge(report.stage.value)}</div>"
        f"<div><span>Termination reason</span>{e(report.termination_reason.value if report.termination_reason else 'not terminated')}</div>"
        f"<div><span>Execution mode</span>{badge(report.execution_mode.value)}</div>"
        f"<div><span>Supervisor steps</span>{e(report.step)}</div>"
        f"<div><span>Decision provider</span>{e(report.provider.get('provider'))}"
        f"{' / ' + e(report.provider.get('model')) if report.provider.get('model') else ''}</div>"
        f"<div><span>Provider endpoint</span>{e(report.provider.get('endpoint'))}</div>"
        "</div></header>"
    )

    flow = '<div class="flow">' + '<span class="arrow" aria-hidden="true">→</span>'.join(
        f'<div class="step"><b>{e(w["stage"])}</b>{badge(w["status"])}</div>' for w in report.workflow
    ) + "</div>"
    overview = _section("Workflow overview", flow + (
        '<p class="note">Statuses are read from recorded gate results and observations: '
        "PASS, REVIEW, STOP, BLOCKED, FAILED, NOT RUN.</p>"), "overview")

    inp = report.input
    input_card = _section("Input", _dl([
        ("Artifact ID", f"<code>{e(inp.get('artifact_id'))}</code>"),
        ("File name", e(inp.get("filename"))),
        ("Size (bytes)", e(inp.get("size_bytes"))),
        ("SHA256", _hash(inp.get("sha256"))),
    ]), "input")

    b = report.build
    build_card = _section("Genome build", _dl([
        ("Resolver status", e(b.get("status"))),
        ("Resolved build", f"<strong>{e(b.get('genome_build'))}</strong>"),
        ("Confidence", e(b.get("confidence"))),
        ("Contract gate decision", e(b.get("gate_decision"))),
        ("Build gate result", f"{badge(b['gate']['status'])} <code>{e(b['gate']['rule_id'])}</code>"),
        ("Method", e(b.get("method"))),
        ("Resolver / tool", _tool(b.get("tool"))),
        ("Execution mode", badge(modes.build_resolver.value)),
        ("Build contract", _artifact(b.get("artifact"))),
    ]), "build")

    h = report.harmonisation
    drop, mismatch = h.get("dl003_drop_gate") or {}, h.get("dl005_reference_mismatch_gate") or {}

    def gate_text(gate: dict[str, Any], fraction: str, limit: str) -> str:
        if not gate:
            return badge(None)
        status = gate_status(gate)
        text = f"{badge(status)} fraction {e(gate.get(fraction))} (limit {e(gate.get(limit))})"
        check = gate.get("consistency") or {}
        if status == "INCONSISTENT":
            text += (f' <span class="warnline">stored verdict requires_review={e(str(gate.get("requires_review")).lower())}'
                     f" contradicts its own numbers: {e(check.get('detail'))}</span>")
        return text

    harm_card = _section("Harmonisation", '<div class="grid2">' + _dl([
        ("Harmonise", f"{badge(h['harmonise']['status'])} <code>{e(h['harmonise']['rule_id'])}</code>"),
        ("H1/H2 validation", f"{badge(h['validation']['status'])} <code>{e(h['validation']['rule_id'])}</code>"),
        ("H1 rows (full)", e(h.get("h1_rows"))),
        ("H2 rows (analysis-ready)", e(h.get("h2_rows"))),
        ("Excluded rows", e(h.get("excluded_rows"))),
        ("Review rows", e(h.get("review_rows"))),
        ("Filtering policy", f"<code>{e(h.get('filtering_policy'))}</code>"),
        ("DL-003 drop gate", gate_text(drop, "excluded_fraction", "max_excluded_fraction")),
        ("DL-005 SNV mismatch gate", gate_text(mismatch, "snv_reference_mismatch_fraction", "max_fraction")),
    ]) + _dl([
        ("H1 artifact", _artifact(h.get("h1"))),
        ("H2 artifact", _artifact(h.get("h2"))),
        ("Manifest", _artifact(h.get("manifest"))),
        ("Harmoniser / tool", _tool(h.get("tool"))),
        ("Execution mode", badge(modes.harmonisation.value)),
    ]) + "</div>", "harmonisation")

    p = report.postgwas
    post_card = _section("Post-GWAS", _dl([
        ("Execution status", f"{e(p.get('status'))} · gate {badge(p['gate']['status'])}"),
        ("Operations completed", e(", ".join(p.get("operations_completed") or []) or None)),
        ("Genome build / ancestry", e(f"{p.get('genome_build')} / {p.get('ancestry')}")),
        ("LD reference panel", e(p.get("ld_reference_panel"))),
        ("Ranked genes", e(p.get("gene_ranking_rows"))),
        ("Result contract", _artifact(p.get("result"))),
        ("Gene ranking", _artifact(p.get("gene_ranking"))),
        ("Tool(s)", "<br>".join(_tool(t) for t in p.get("tools") or []) or "n/a"),
        ("Execution mode", badge(modes.postgwas.value)),
        ("Tool limitations", "<br>".join(e(x) for x in p.get("limitations") or []) or "none recorded"),
    ]), "postgwas")

    lit = report.literature_retrieval
    targets = _table(["Selection", "Gene", "Post-GWAS tool rank", "Evidence tier"], [
        [e(t.get("rank")), f"<code>{e(t.get('gene'))}</code>", e(t.get("tool_rank")), e(t.get("evidence_tier"))]
        for t in lit.get("selected_targets") or []
    ]) if lit.get("selected_targets") else '<p class="note">No targets selected.</p>'
    lit_rows = [("Target-selection policy", f"<code>{e(lit.get('selection_policy'))}</code> (top {e(lit.get('top_n'))})"),
                ("Gate", badge(lit["gate"]["status"])), ("Execution mode", badge(modes.evidence.value))]
    if lit.get("biotype_preference"):
        pref = lit["biotype_preference"]
        lit_rows.insert(1, ("Biotype preference", f"<code>{e(pref['preferred_biotype'])}</code>: "
                                                  f"{e(pref['basis'])} ({e(pref['reason'])})"))
    queries = ""
    if lit.get("retrieved"):
        sources = lit["results_by_source"]
        lit_rows += [
            ("PubMed results", e(sources.get("PUBMED", 0))),
            ("Europe PMC results", e(sources.get("EUROPE_PMC", 0))),
            ("Unique evidence items", e(lit.get("unique_evidence_items"))),
            ("Evidence bundle", f"{_artifact(lit.get('bundle'))}<br>{e(lit.get('schema_version'))}"),
            ("Retriever", "<br>".join(_tool(t) for t in lit.get("retrieval_tools") or [])),
            ("LLM processing", e(lit.get("llm_processing_location"))),
            ("Interpretation", e(lit.get("interpretation"))),
        ]
        queries = _table(["Target", "Source", "Query", "Results", "Error"], [
            [f"<code>{e(q['target_id'])}</code>", e(q["source"]), e(q["original_query"]), e(q["result_count"]),
             e(q["error"] or "")] for q in lit["queries"]
        ])
    lit_card = _section("Literature evidence", targets + _dl(lit_rows) + queries
                        + f'<p class="statement">{e(lit["statement"])}</p>', "literature")

    decisions = _section("Supervisor decisions", _table(
        ["Step", "Proposed by", "Action", "Guardrail", "Rule", "Result"],
        [[e(d["sequence"]), e(d["proposed_by"]), f"<code>{e(d['action'])}</code>", badge(d["guardrail"]),
          f"<code>{e('all checks passed' if d['rule_id'] == 'ALLOW' else d['rule_id'])}</code>", badge(d["result"])]
         for d in report.decisions],
    ) + (f'<p class="note">Provider decisions: {e(report.provider.get("provider_decisions"))}; forced single-action '
         f'decisions: {e(report.provider.get("forced_decisions"))}; provider attempts: '
         f'{e(report.provider.get("provider_attempts"))} ({e(report.provider.get("invalid_attempts"))} invalid). '
         "Model-stated reasons are kept in the decision log only and are not rendered.</p>"), "decisions")

    hr = report.human_review
    reviews = _table(["Review", "Reason", "Options", "Decision", "Reviewer"], [
        [f"<code>{e(r['review_id'])}</code>", e(r["reason"]), e(", ".join(r["options"])),
         badge(r["decision"] or "PENDING"), e(r["reviewer_id"])] for r in hr["reviews"]
    ]) if hr["reviews"] else '<p class="note">No human review was requested in this run.</p>'
    status = (badge("REVIEW") + f" pending <code>{e(hr['pending'])}</code>") if hr["pending"] else (
        badge("PASS") + " none pending")
    review_card = _section("Human review", _dl([
        ("Review events", e(hr["events"])),
        ("Status", status),
        ("Approvals granted", e(hr["approvals"])),
    ]) + reviews, "review")

    prov = report.provenance
    log = prov["decision_log"]
    verified = report.artifact_verification
    ok = verified["checked"] - len(verified["failed"])
    provenance_card = _section("Provenance & reproducibility", _dl([
        ("Decision log", f"<code>{e(log['relative_path'])}</code><br>{_hash(log.get('sha256'))}"),
        ("Hash-chain verification", f"{badge('PASS' if log.get('chain_verified') else 'FAILED')} "
                                    f"{e(log.get('records'))} records; state matches log head: "
                                    f"{e(log.get('head_state_matches'))}"),
        ("State SHA256", _hash(prov["state_sha256"])),
        ("Run manifest", f"<code>{e(prov['run_manifest']['relative_path'])}</code> — {e(prov['run_manifest']['note'])}"),
        ("Checksum manifest", f"<code>{e(prov['checksums']['relative_path'])}</code> — {e(prov['checksums']['note'])}"),
        ("Artifact hash verification", f"{badge('PASS' if not verified['failed'] else 'FAILED')} "
                                       f"{e(ok)}/{e(verified['checked'])} verified at report time"),
    ]) + _table(["Artifact", "Role", "Path (run-relative)", "SHA256"], [
        [f"<code>{e(a.artifact_id)}</code>", e(a.role), f"<code>{e(prov['artifact_paths'].get(a.artifact_id))}</code>",
         _hash(a.sha256)] for a in report.artifacts
    ]), "provenance")

    modes_card = _section("Declared tool execution modes", _table(["Tool interface", "Mode"], [
        [e("Build resolver"), badge(modes.build_resolver.value)], [e("Harmonisation"), badge(modes.harmonisation.value)],
        [e("Post-GWAS"), badge(modes.postgwas.value)], [e("Literature evidence"), badge(modes.evidence.value)],
    ]), "modes")

    warnings = "".join(f"<li>{e(w)}</li>" for w in report.warnings) or "<li>none</li>"
    limitations = _section("Limitations", "<ul>" + "".join(f"<li>{e(x)}</li>" for x in report.limitations)
                           + "</ul><h2>Warnings</h2><ul>" + warnings + "</ul>", "limitations")
    footer = (f"<footer>Deterministic presentation of <code>{e(report.schema_version)}</code> for run "
              f"<code>{e(report.run_id)}</code>. No scientific value is computed by this page.</footer>")
    return {"header": header, "overview": overview, "input": input_card, "build": build_card,
            "harmonisation": harm_card, "postgwas": post_card, "literature": lit_card, "decisions": decisions,
            "review": review_card, "provenance": provenance_card, "modes": modes_card, "limitations": limitations,
            "footer": footer}
