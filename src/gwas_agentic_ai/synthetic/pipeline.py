"""Post-run evaluation for a SYNTHETIC validation directory (truth is read only here, after the run).

Reads the finished Supervisor run, verifies its provenance, confirms the truth set is unchanged and was
never visible to the Supervisor or its tools, scores harmoniser outputs against the truth set, draws
deterministic plots from the written artifacts, and writes the synthetic validation report plus a
top-level SHA256SUMS.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gwas_agentic_ai.contracts.evidence import EvidenceBundleV2
from gwas_agentic_ai.contracts.supervisor import SupervisorReportV1, SupervisorStateV1, SupervisorVerdict
from gwas_agentic_ai.provenance.run_store import RunStore
from gwas_agentic_ai.reporting import plots
from gwas_agentic_ai.supervisor.artifacts import artifact_ref, load_contract, verify_artifact
from gwas_agentic_ai.supervisor.decision_log import verify_decision_log
from gwas_agentic_ai.supervisor.hashing import file_sha256
from gwas_agentic_ai.supervisor.state import state_sha256
from gwas_agentic_ai.tools.harmonisation.analysis_ready import row_disposition

from .evaluation import ROW_TABLE_COLUMNS, evaluate, read_table, transformation_examples
from .generator import SYNTHETIC_LABEL, write_tsv
from .report import (
    SYNTHETIC_LIMITATIONS,
    PlotRecordV1,
    SyntheticValidationReportV1,
    render_synthetic_html,
    render_synthetic_markdown,
)

GUARDRAIL_RULES = [
    ("G1", "action is in the Phase 3 allowlist", "BLOCK"),
    ("G2", "action is legal from the current state", "BLOCK"),
    ("G3", "no parameters on the action", "BLOCK"),
    ("G4", "artifact references registered and exactly the current set", "BLOCK"),
    ("G5", "referenced artifacts re-hash to recorded SHA256/size", "STOP"),
    ("G6/G8", "prerequisite passed; unapproved review gate needs review", "BLOCK / HUMAN_REVIEW"),
    ("G7", "open scientific gate restricts actions", "BLOCK"),
    ("G9", "repeated identical action limit", "HUMAN_REVIEW"),
    ("G10", "tool retry limit", "HUMAN_REVIEW"),
    ("G11", "step budget (before any provider call)", "STOP"),
    ("G12", "consecutive-block limit", "STOP"),
    ("G13", "agent STOP is never success", "—"),
    ("G14", "cloud endpoint without approval", "STOP"),
]
QUERY_SHAPE = re.compile(r"^SYNGENE\d{3} synthetic validation trait genome-wide association study$")
TEXT_SUFFIXES = {".json", ".jsonl", ".md", ".html", ".yaml", ".yml", ".tsv", ".txt", ".log"}


def _rel(out: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(out.resolve()).as_posix()
    except ValueError:
        return path.name


def _truth_isolated(out: Path, run_dir: Path, truth_path: Path, truth_sha: str) -> dict[str, Any]:
    """Prove no Supervisor-visible file mentions the truth set (path, file name or hash)."""
    needles = {str(truth_path.resolve()), truth_path.name, truth_sha, str((out / "truth").resolve())}
    hits = []
    for base in (run_dir, out / "input"):
        for path in sorted(base.rglob("*")):
            if path.is_file() and path.suffix in TEXT_SUFFIXES:
                text = path.read_text(encoding="utf-8", errors="replace")
                hits += [f"{_rel(out, path)}: {needle}" for needle in needles if needle in text]
    return {"verified": not hits, "scanned": [_rel(out, run_dir), "input"], "hits": hits}


def _plot(out: Path, plot_id: str, title: str, svg: str, source, rule: str, count: int) -> tuple[PlotRecordV1, str]:
    path = out / "validation" / "plots" / f"{plot_id}.svg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(svg, encoding="utf-8")
    record = PlotRecordV1(plot_id=plot_id, title=title,
                          artifact=artifact_ref(path, artifact_id=f"plot:{plot_id}", role="synthetic_validation_plot"),
                          source_artifact_id=source.artifact_id, source_sha256=source.sha256, filter_rule=rule,
                          values_plotted=count)
    return record, svg


def _literature(state: SupervisorStateV1) -> dict[str, Any]:
    ref_id = state.current_roles.get("evidence_bundle")
    if ref_id is None:
        return {"evidence_port": "NOT RUN"}
    bundle_ref = state.artifacts[ref_id]
    bundle = load_contract(bundle_ref, EvidenceBundleV2)
    manifest = json.loads(verify_artifact(state.artifacts[state.current_roles["evidence_integration_manifest"]]).read_text())
    per_source = Counter()
    for query in bundle.query_records:
        per_source[query.source.value] += len(query.result_identifiers)
    doi_records = sum(1 for item in bundle.evidence_items if item.doi and item.access_scope.value != "PREPRINT")
    queries = [{"query": q.executed_query, "source": q.source.value, "results": len(q.result_identifiers),
                "error": q.error} for q in bundle.query_records]
    retriever = manifest.get("retriever", {})
    hosts = ["eutils.ncbi.nlm.nih.gov (PubMed E-utilities)",
             "www.ebi.ac.uk/europepmc (Europe PMC REST)",
             f"api.openalex.org: {'contacted for ' + str(doi_records) + ' DOI-bearing record(s)' if doi_records else 'not contacted (no DOI-bearing records)'}"]
    return {
        "evidence_port": "REAL", "retrieval": "LIVE", "pubmed": "LIVE", "europe_pmc": "LIVE",
        "retrieval_timestamp": min((q.searched_at for q in bundle.query_records), default=None).isoformat()
        if bundle.query_records else None,
        "retriever": f"{retriever.get('name')} {retriever.get('version')} @ {str(retriever.get('git_commit'))[:12]}"
                     f"{' (dirty)' if manifest.get('retriever_dirty') else ''}",
        "pubmed_results": per_source.get("PUBMED", 0), "europe_pmc_results": per_source.get("EUROPE_PMC", 0),
        "unique_evidence_items": len(bundle.evidence_items), "bundle_artifact_id": bundle.bundle_artifact_id,
        "bundle_sha256": bundle_ref.sha256, "network_hosts": hosts, "queries": queries,
        "queries_only_synthetic_terms": all(QUERY_SHAPE.fullmatch(q["query"]) for q in queries),
        "data_sent": (
            "PubMed and Europe PMC: query strings only (synthetic gene identifier + synthetic trait text + the "
            "fixed policy template words 'genome-wide association study')"
            + (f"; OpenAlex: the DOIs of {doi_records} public record(s) returned by the searches (retriever "
               "access enrichment)" if doi_records else "; OpenAlex: nothing (no DOI-bearing records)")
            + ". No synthetic rows, variants, alleles, effect sizes, truth data, local paths or hashes were sent."),
        "result_note": ("Search engines may relax or drop unmatched query terms (e.g. the synthetic gene "
                        "identifiers); retrieved records are therefore not evidence about the synthetic genes."),
        "warnings": list(bundle.warnings), "llm_processing_location": bundle.llm_processing_location.value,
    }


def evaluate_and_report(out: Path, *, run_id: str) -> dict[str, Any]:
    out = out.resolve()
    store = RunStore(out / "store")
    run_dir = out / "store" / run_id
    sup = run_dir / "supervisor"
    state = SupervisorStateV1.model_validate_json((sup / "state.json").read_text(encoding="utf-8"))
    records = verify_decision_log(sup / "decisions.jsonl", run_id=run_id)
    chain_ok = bool(records) and records[-1].state_after_sha256 == state_sha256(state)
    run_checksums_ok = (run_dir / "SHA256SUMS").exists() and store.verify(run_id) == []
    supervisor_ref = artifact_ref(sup / "final_report.json", artifact_id=f"{run_id}:final-report",
                                  role="supervisor_final_report")
    supervisor_report = SupervisorReportV1.model_validate_json((sup / "final_report.json").read_text(encoding="utf-8"))

    truth_path = out / "truth" / "truth_set.tsv"
    truth_manifest = json.loads((out / "truth" / "truth_manifest.json").read_text(encoding="utf-8"))
    truth_sha = file_sha256(truth_path)
    isolation = _truth_isolated(out, run_dir, truth_path, truth_sha)
    truth = read_table(truth_path)

    h1_ref = state.artifacts[state.current_roles["full_harmonisation"]]
    h2_ref = state.artifacts[state.current_roles["analysis_ready"]]
    h1_rows = read_table(verify_artifact(h1_ref))
    h2_rows = read_table(verify_artifact(h2_ref))
    derived_candidates = sorted(verify_artifact(h1_ref).parent.glob("*derived-grch38*.harmonized.tsv.gz"))
    derived_rows = read_table(derived_candidates[0]) if len(derived_candidates) == 1 else None
    checks, metrics = evaluate(truth, h1_rows, {row["source_row_id"] for row in h2_rows}, derived_rows)
    eaf_failures = next(c for c in metrics["categories"] if c["category"].startswith("EAF"))["incorrect"]
    if eaf_failures:
        metrics["eaf_root_cause"] = (
            "Investigated after run 003: GWASLab check_range casts EAF to float32 "
            "(gwaslab/qc/qc_sanity_check.py, dtype='float32'), e.g. float32(1) − float32(0.8683) = 0.13169998. "
            "The strict pre-specified tolerance (1e-9) is kept as the reported result.")
    write_tsv(out / "validation" / "row_level_validation.tsv", checks, ROW_TABLE_COLUMNS)
    row_ref = artifact_ref(out / "validation" / "row_level_validation.tsv", artifact_id="row-level-validation",
                           role="synthetic_row_level_validation")
    (out / "validation" / "truth_validation.json").write_text(json.dumps({
        "label": SYNTHETIC_LABEL, "run_id": run_id, "metrics": metrics,
        "derived_grch38_artifact": None if derived_rows is None else {
            "path": _rel(out, derived_candidates[0]), "sha256": file_sha256(derived_candidates[0])},
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    examples = transformation_examples(truth, h1_rows, checks)

    # Plots: H2 = governed analysis-ready PASS rows; H1 for status counts. No extra filtering.
    pts = [(int(r["chr"]), int(r["pos"]), float(r["pvalue"])) for r in h2_rows]
    pvals = [p for _, _, p in pts]
    betas = [float(r["beta"]) for r in h2_rows]
    eafs = [float(r["effect_allele_frequency"]) for r in h2_rows]
    h2_rule = "all H2 analysis-ready (PASS) rows; no further filtering"
    span = max(abs(b) for b in betas) if betas else 1.0
    made = [
        _plot(out, "manhattan", "Manhattan plot (H2 analysis-ready rows)", plots.manhattan(
            pts, title="Manhattan plot — SYNTHETIC data (H2)", desc=h2_rule), h2_ref, h2_rule + "; lines at 5e-8 and 1e-5", len(pts)),
        _plot(out, "qq", "QQ plot (H2 analysis-ready rows)", plots.qq(
            pvals, title="QQ plot — SYNTHETIC data (H2)", desc=h2_rule), h2_ref, h2_rule, len(pvals)),
        _plot(out, "pvalue_hist", "P-value distribution (H2)", plots.histogram(
            pvals, bins=20, value_range=(0.0, 1.0), title="P-value distribution — SYNTHETIC (H2)", xlabel="p-value",
            desc=h2_rule), h2_ref, h2_rule + "; 20 bins on [0, 1]", len(pvals)),
        _plot(out, "beta_hist", "BETA distribution (H2, harmonised orientation)", plots.histogram(
            betas, bins=40, value_range=(-span, span), title="BETA distribution — SYNTHETIC (H2)", xlabel="beta",
            desc=h2_rule), h2_ref, h2_rule + f"; 40 bins on [−{span:g}, {span:g}]", len(betas)),
        _plot(out, "eaf_hist", "EAF distribution (H2, harmonised effect allele)", plots.histogram(
            eafs, bins=20, value_range=(0.0, 1.0), title="EAF distribution — SYNTHETIC (H2)", xlabel="effect allele frequency",
            desc=h2_rule), h2_ref, h2_rule + "; 20 bins on [0, 1]", len(eafs)),
    ]
    dispositions = Counter(row_disposition(r) for r in h1_rows)
    labels = ["PASS", "REVIEW", "EXCLUDED"]
    made.append(_plot(out, "qc_status", "H1 row disposition (governed H1→H2 rule)", plots.bar_chart(
        labels, [dispositions.get(x, 0) for x in labels], title="Harmonisation disposition — SYNTHETIC (H1)",
        xlabel="Disposition", desc="all H1 rows; disposition = hub row_disposition", highlight=("REVIEW",)),
        h1_ref, "all H1 rows; disposition by the hub's governed row_disposition rule", len(h1_rows)))
    statuses = Counter(r.get("reference_alignment_status", "NA") for r in h1_rows)
    status_labels = sorted(statuses, key=lambda s: (-statuses[s], s))
    made.append(_plot(out, "alignment_status", "H1 reference-alignment status", plots.bar_chart(
        [s.replace("_REQUIRED", "").replace("REFERENCE_", "REF_") for s in status_labels],
        [statuses[s] for s in status_labels], title="Reference-alignment status — SYNTHETIC (H1)",
        xlabel="reference_alignment_status", desc="all H1 rows"), h1_ref, "all H1 rows", len(h1_rows)))
    ranking_id = state.current_roles.get("gene_ranking")
    if ranking_id:
        ranking_ref = state.artifacts[ranking_id]
        ranking = read_table(verify_artifact(ranking_ref))[:10]
        made.append(_plot(out, "top_genes", "Top-ranked synthetic genes (post-GWAS rank)", plots.horizontal_bars(
            [f"{r['gene_symbol']} ({r.get('evidence_tier', '')})" for r in ranking],
            [len(ranking) + 1 - int(r["rank"]) for r in ranking], title="Post-GWAS gene ranking — SYNTHETIC genes",
            xlabel="inverse rank (higher = better rank)", desc="first 10 rows of the post-GWAS gene ranking"),
            ranking_ref, "first 10 rows in the tool's rank order; bar length = N + 1 − rank", len(ranking)))
    plot_records = [record for record, _ in made]
    svgs = {record.plot_id: svg for record, svg in made}

    generation = json.loads((out / "input" / "generation_manifest.json").read_text(encoding="utf-8"))
    sites = json.loads((out / "references" / "sites.manifest.json").read_text(encoding="utf-8"))
    refs = json.loads((out / "references" / "synthetic_references_manifest.json").read_text(encoding="utf-8"))
    verdicts = Counter(r.guardrail.verdict.value for r in records if r.guardrail)
    report = SyntheticValidationReportV1(
        run_id=run_id,
        generated_at=datetime.now(UTC),
        supervisor_report=supervisor_report,
        supervisor_report_artifact=supervisor_ref,
        dataset={
            **{k: generation.get(k) for k in ("label", "generator_version", "seed", "variants", "planted_rows",
                                               "signal_windows", "genome_wide_significant_input_rows",
                                               "exclusion_cases_omitted")},
            "input_artifact": {"path": "input/synthetic_sumstats.tsv", "sha256": generation["input_sha256"]},
            "sites_note": f"{sites['selected']} real GRCh37 1000G/dbSNP sites (FASTA REF and dbSNP-157 rsID "
                          f"verified); {sites.get('without_unique_grch38_position')} without a unique GRCh38 position",
        },
        truth={"path": "truth/truth_set.tsv", "sha256": truth_sha, "rows": len(truth),
               "written_at": truth_manifest["written_at"], "unchanged": truth_sha == truth_manifest["truth_sha256"],
               "isolation_verified": isolation["verified"], "isolation": isolation},
        truth_validation=metrics,
        row_level_artifact=row_ref,
        examples=examples,
        plots=plot_records,
        synthetic_references={
            "LD panel": f"synthetic_ld_panel.bed/bim/fam ({refs['panel_individuals']} synthetic individuals)",
            "Gene intervals": f"synthetic_genes_grch37.tsv ({refs['genes']} SYNGENE intervals)",
            "Annotation": "synthetic_vep_grch37.json (VEP-format; VEP not executed)",
            "Warning": refs["warning"],
        },
        literature_live=_literature(state),
        guardrails={
            "policy": f"{state.policy_id}@{state.policy_version}",
            "verdicts": dict(sorted(verdicts.items())),
            "non_allow_rules": sorted({r.guardrail.rule_id for r in records
                                       if r.guardrail and r.guardrail.verdict != SupervisorVerdict.ALLOW}),
            "rules": GUARDRAIL_RULES,
            "provider_note": "DeterministicBaselineProvider (no model); identical schema, guardrails and provenance as a model",
        },
        provenance={"run_dir": _rel(out, run_dir), "chain_ok": chain_ok, "run_checksums_ok": run_checksums_ok,
                    "top_level_checksums": "SHA256SUMS at the validation-directory root covers every file "
                                           "(written after this report)"},
        limitations=[*SYNTHETIC_LIMITATIONS, *supervisor_report.limitations],
    )
    (out / "final_report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
    (out / "final_report.md").write_text(render_synthetic_markdown(report), encoding="utf-8")
    (out / "final_report.html").write_text(render_synthetic_html(report, svgs), encoding="utf-8")

    files = sorted(p for p in out.rglob("*") if p.is_file() and p != out / "SHA256SUMS" and "__pycache__" not in p.parts)
    (out / "SHA256SUMS").write_text("".join(f"{file_sha256(p)}  {_rel(out, p)}\n" for p in files), encoding="utf-8")
    summary = {"run_id": run_id, "stage": supervisor_report.stage.value, "chain_ok": chain_ok,
               "run_checksums_ok": run_checksums_ok, "truth_unchanged": report.truth["unchanged"],
               "truth_isolated": isolation["verified"], "checks_failed": metrics["checks_failed"],
               "files_in_sha256sums": len(files)}
    print(json.dumps(summary, indent=2))
    return summary


def verify_top_level(out: Path) -> list[str]:
    """Return files whose bytes differ from the top-level SHA256SUMS (empty = intact)."""
    bad = []
    for line in (out / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, relative = line.split("  ", 1)
        path = out / relative
        if not path.is_file() or file_sha256(path) != digest:
            bad.append(relative)
    return bad
