"""Full pipeline report: numbers equal the run artifacts, renders are identical except the timestamp, fail closed."""

from __future__ import annotations

import csv
import gzip
import io
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from gwas_agentic_ai.reporting import plots
from gwas_agentic_ai.reporting.pipeline_report import PipelineReportError, _ld_recheck, _qc, build_pipeline_report
from gwas_agentic_ai.reporting.pipeline_report_html import render_pipeline_html
from gwas_agentic_ai.supervisor.report import LIMITATIONS, LITERATURE_STATEMENT
from gwas_agentic_ai.tools.harmonisation.analysis_ready import row_disposition
from supervisor_helpers import ActionScript, happy_script, start

T1 = datetime(2026, 10, 7, 9, 0, tzinfo=UTC)
T2 = datetime(2026, 10, 8, 17, 30, tzinfo=UTC)
REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def run_dir(tmp_path):
    supervisor = start(tmp_path, ActionScript(happy_script()))
    supervisor.run()
    return supervisor._run.path


def _rows(path: Path) -> list[dict[str, str]]:
    raw = path.read_bytes()
    text = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()
    return list(csv.DictReader(io.StringIO(text), delimiter="\t"))


def _artifact(run: Path, report, role: str) -> Path:
    paths = report.supervisor_report.provenance["artifact_paths"]
    state = json.loads((run / "supervisor/state.json").read_text())
    return run / paths[state["current_roles"][role]]


def test_harmonisation_numbers_equal_artifacts(run_dir):
    report, _ = build_pipeline_report(run_dir, generated_at=T1)
    h1 = _rows(_artifact(run_dir, report, "full_harmonisation"))
    h2 = _rows(_artifact(run_dir, report, "analysis_ready"))
    counted = {key: sum(row_disposition(r) == key for r in h1) for key in ("PASS", "REVIEW", "EXCLUDED")}
    assert (report.summary["rows_in"], report.summary["rows_out"]) == (len(h1), len(h2))
    assert report.harmonisation["dispositions"] == counted
    assert report.qc["rows"] == len(h2)


def test_post_gwas_and_literature_numbers_equal_artifacts(run_dir):
    report, _ = build_pipeline_report(run_dir, generated_at=T1)
    ranking = _rows(_artifact(run_dir, report, "gene_ranking"))
    bundle = json.loads(_artifact(run_dir, report, "evidence_bundle").read_text())
    assert report.summary["genes"] == len(ranking)
    assert [g["gene_symbol"] for g in report.postgwas["gene_ranking"]] == [r["gene_symbol"] for r in ranking]
    assert report.summary["papers"] == len(bundle["evidence_items"])
    assert {p["evidence_id"] for p in report.literature["papers"]} == {i["evidence_id"] for i in bundle["evidence_items"]}


def test_decision_rows_equal_the_decision_log(run_dir):
    report, _ = build_pipeline_report(run_dir, generated_at=T1)
    records = [json.loads(line) for line in (run_dir / "supervisor/decisions.jsonl").read_text().splitlines()]
    assert [d["sequence"] for d in report.decisions] == [r["sequence"] for r in records]
    assert report.summary["human_reviews"] == 0


def test_rerender_is_identical_except_timestamp(run_dir):
    first, figures_1 = build_pipeline_report(run_dir, generated_at=T1)
    second, figures_2 = build_pipeline_report(run_dir, generated_at=T2)
    html_1 = render_pipeline_html(first, figures_1).replace(T1.isoformat(), "<T>")
    html_2 = render_pipeline_html(second, figures_2).replace(T2.isoformat(), "<T>")
    assert html_1 == html_2
    assert first.model_dump_json(exclude={"generated_at", "supervisor_report"}) == \
        second.model_dump_json(exclude={"generated_at", "supervisor_report"})


def test_rendered_page_has_no_absolute_paths(run_dir):
    report, figures = build_pipeline_report(run_dir, generated_at=T1)
    html = render_pipeline_html(report, figures)
    assert str(run_dir.parent) not in html and str(Path.home()) not in html


def test_changed_run_file_fails_closed(run_dir):
    report, _ = build_pipeline_report(run_dir, generated_at=T1)
    target = _artifact(run_dir, report, "gene_ranking")
    target.write_text(target.read_text() + "\n", encoding="utf-8")
    with pytest.raises(PipelineReportError):
        build_pipeline_report(run_dir, generated_at=T1)


def test_unfinalised_run_is_refused(run_dir):
    (run_dir / "SHA256SUMS").unlink()
    with pytest.raises(PipelineReportError, match="not finalised"):
        build_pipeline_report(run_dir, generated_at=T1)


def test_limitations_are_collected_and_ai_section_is_reserved(run_dir):
    report, figures = build_pipeline_report(run_dir, generated_at=T1)
    texts = [item["text"] for item in report.limitations]
    assert all(text in texts for text in LIMITATIONS) and LITERATURE_STATEMENT in texts
    assert report.ai_interpretation["status"] == "NOT_IMPLEMENTED"
    assert "AI interpretation — not implemented" in render_pipeline_html(report, figures)


def test_lambda_gc_is_one_at_the_null_median():
    section = _qc([{"pvalue": "0.5", "chr": "1", "pos": str(i)} for i in range(1, 6)], {})
    assert section["lambda_gc"] == pytest.approx(1.0, rel=1e-12)


def test_p_value_outside_unit_interval_fails_closed():
    with pytest.raises(PipelineReportError, match="outside"):
        _qc([{"pvalue": "0", "chr": "1", "pos": "1"}], {})


def _recheck(tmp_path: Path, **overrides) -> tuple[Path, list[dict]]:
    leads = [{"locus_id": "L1", "rsid": "rsA", "chromosome": "1", "position": 100, "h2_p": "1e-20"},
             {"locus_id": "L2", "rsid": "rsB", "chromosome": "1", "position": 900000, "h2_p": "1e-10"}]
    pairs = [{"snp_a": "rsA", "snp_b": "rsB", "bp_a": 100, "bp_b": 900000, "r2": 0.5, "distance_bp": 899900,
              "within_clump_kb": False}]
    merged = [{"merged_locus_id": "M0001", "index_lead": "rsA", "chromosome": "1", "span_bp": [100, 900000],
               "member_leads": [{"locus_id": "L1", "rsid": "rsA", "position": 100, "p_value": 1e-20},
                                {"locus_id": "L2", "rsid": "rsB", "position": 900000, "p_value": 1e-10}],
               "linking_pairs": [{"rsid_a": "rsA", "rsid_b": "rsB", "r2": 0.5}]}]
    data = {"schema_version": "postgwas_positional_validation.v1", "run_id": "run", "analysis_ready_sha256": "a" * 64,
            "leads": [{"rsid": "rsA"}, {"rsid": "rsB"}], "merged_loci": {"loci": merged},
            "checks": {"V2_leads_independent": {"pairs": pairs, "command": "plink --r2", "threshold_r2": 0.1,
                                                "clump_kb": 250, "passed": False, "max_r2": 0.5}}}
    data.update(overrides)
    path = tmp_path / "recheck.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path, leads


def test_ld_recheck_merges_leads_and_records_its_sha256(tmp_path):
    path, leads = _recheck(tmp_path)
    external = []
    ld = _ld_recheck(path, "run", "a" * 64, leads, external)
    assert [m["merged_locus_id"] for m in ld["merged_loci"]] == ["M0001"] and ld["matrix"]["rows"][0][1] == 0.5
    assert external[0]["kind"] == "ld_recheck" and external[0]["sha256"] == ld["sha256"]


def test_ld_recheck_for_another_run_is_refused(tmp_path):
    path, leads = _recheck(tmp_path, run_id="other")
    with pytest.raises(PipelineReportError, match="for this run"):
        _ld_recheck(path, "run", "a" * 64, leads, [])


def test_ld_recheck_with_inconsistent_merge_is_refused(tmp_path):
    path, leads = _recheck(tmp_path, merged_loci={"loci": []})
    with pytest.raises(PipelineReportError, match="merged loci"):
        _ld_recheck(path, "run", "a" * 64, leads, [])


def test_regional_manhattan_requires_one_chromosome():
    with pytest.raises(ValueError):
        plots.regional_manhattan([(1, 1, 0.5), (2, 1, 0.5)], title="t", desc="d")


@pytest.mark.scientific_external
def test_howard_run_numbers_equal_artifacts():
    run = os.environ.get("GWAS_PIPELINE_REPORT_RUN")
    if not run or not Path(run, "SHA256SUMS").is_file():
        pytest.skip("GWAS_PIPELINE_REPORT_RUN does not point at a finalised Howard run")
    recheck = REPO / "docs/validation/HOWARD_POSTGWAS_POSITIONAL.json"
    report, _ = build_pipeline_report(run, generated_at=T1, ld_recheck=recheck)
    base = Path(run)
    loci = _rows(next(base.glob("outputs/*-run_post_gwas-attempt-*/postgwas/scientific/clumping/loci.tsv")))
    assert [l["rsid"] for l in report.postgwas["leads"]] == [r["lead_variant"] for r in loci]
    assert [l["clump_size"] for l in report.postgwas["leads"]] == [int(r["number_of_members"]) for r in loci]
    expected = json.loads(recheck.read_text())
    assert [m["index_lead"] for m in report.postgwas["ld"]["merged_loci"]] == \
        [m["index_lead"] for m in expected["merged_loci"]["loci"]]
    assert report.postgwas["vep"]["status"] == "NOT_RUN"
