"""Deterministic report presentation: one SupervisorReportV1 rendered as JSON, Markdown and HTML."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.harmonisation import HarmonisationManifestV1
from gwas_agentic_ai.contracts.supervisor import (
    ExecutionMode,
    ReviewDecisionKind,
    SupervisorReportV1,
    ToolExecutionModesV1,
)
from gwas_agentic_ai.provenance.run_store import RunStore
from gwas_agentic_ai.supervisor import Supervisor
from gwas_agentic_ai.supervisor.artifacts import load_contract
from gwas_agentic_ai.supervisor.errors import SupervisorIntegrityError
from gwas_agentic_ai.supervisor.hashing import file_sha256
from gwas_agentic_ai.supervisor.report import FIXTURE_WARNING, LITERATURE_STATEMENT, build_report, render_markdown
from gwas_agentic_ai.supervisor.report_html import render_html
from tests.supervisor_helpers import (
    ActionScript,
    FakeBuildResolver,
    decide,
    happy_script,
    inputs,
    metadata_artifact,
    now,
    policy,
    start,
    tools,
)

REAL = ToolExecutionModesV1(build_resolver=ExecutionMode.REAL, harmonisation=ExecutionMode.REAL,
                            postgwas=ExecutionMode.REAL, evidence=ExecutionMode.REAL)


@pytest.fixture
def completed(tmp_path):
    supervisor = start(tmp_path, ActionScript(happy_script()))
    supervisor.run()
    return supervisor


def outputs(supervisor):
    directory = supervisor.supervisor_dir
    report = SupervisorReportV1.model_validate_json((directory / "final_report.json").read_text())
    return report, (directory / "final_report.html").read_text(), (directory / "final_report.md").read_text()


def test_all_three_final_reports_are_generated(completed):
    for name in ("final_report.json", "final_report.md", "final_report.html"):
        assert (completed.supervisor_dir / name).is_file()
    step_report = completed.state.artifacts[completed.state.current_roles["supervisor_report_html"]]
    assert step_report.uri.endswith("supervisor_report.html")


def test_html_and_markdown_are_pure_presentations_of_the_json_report(completed):
    report, html, markdown = outputs(completed)
    assert render_html(report) == html
    assert render_markdown(report) == markdown
    assert f"<code>{report.run_id}</code>" in html and report.run_id == completed.state.run_id


def test_build_result_is_rendered_from_the_build_contract(completed):
    report, html, markdown = outputs(completed)
    assert (report.build["genome_build"], report.build["confidence"], report.build["gate"]["status"]) == (
        "GRCh37", "HIGH", "PASS")
    assert "<strong>GRCh37</strong>" in html and "BUILD_GATE_PROCEED" in html and "fake-build 1" in html
    assert "build GRCh37; confidence HIGH" in markdown


def test_h1_h2_counts_match_the_harmonisation_contract(completed):
    report, html, markdown = outputs(completed)
    state = completed.state
    manifest = load_contract(state.artifacts[state.current_roles["harmonisation_manifest"]], HarmonisationManifestV1)
    h = report.harmonisation
    assert (h["h1_rows"], h["h2_rows"], h["excluded_rows"], h["review_rows"]) == (
        manifest.canonical_output.row_count, manifest.analysis_ready_output.row_count,
        manifest.canonical_output.excluded_rows, manifest.canonical_output.review_rows) == (3, 2, 1, 0)
    for label, value in (("H1 rows (full)", 3), ("H2 rows (analysis-ready)", 2), ("Excluded rows", 1),
                         ("Review rows", 0)):
        assert f"<dt>{label}</dt><dd>{value}</dd>" in html
    assert "H1 rows: 3 (included 2, excluded 1, review 0); H2 analysis-ready rows: 2" in markdown
    assert h["filtering_policy"] == "gwas_agentic_ai.harmonisation.analysis_ready@1.0.0"
    assert h["dl003_drop_gate"]["requires_review"] is False and h["dl005_reference_mismatch_gate"]["requires_review"] is False


def test_tool_execution_mode_and_fixture_warning_are_shown(completed):
    report, html, markdown = outputs(completed)
    assert report.execution_mode == ExecutionMode.FIXTURE
    assert FIXTURE_WARNING in html and FIXTURE_WARNING in markdown
    assert html.count('<span class="badge warn">FIXTURE</span>') >= 5
    assert all(o["execution_mode"] == "FIXTURE" for o in report.observations if o["execution_mode"])


def test_real_runs_do_not_claim_fixture_execution(completed):
    report, _, _ = outputs(completed)
    real = report.model_copy(update={"execution_mode": ExecutionMode.REAL, "tool_execution_modes": REAL})
    html = render_html(real)
    assert FIXTURE_WARNING not in html and FIXTURE_WARNING not in render_markdown(real)
    assert ">FIXTURE<" not in html and "Declared execution mode: REAL" in html


def test_report_mode_must_follow_declared_tool_modes(completed):
    report, _, _ = outputs(completed)
    with pytest.raises(ValidationError):
        SupervisorReportV1.model_validate({**report.model_dump(mode="json"), "execution_mode": "REAL"})


def test_reopening_with_different_declared_modes_is_rejected(tmp_path):
    build = FakeBuildResolver(["AMBIGUOUS"])
    supervisor = start(tmp_path, ActionScript([("RESOLVE_BUILD",), ("REQUEST_HUMAN_REVIEW",)]),
                       tool_set=tools(tmp_path, build=build))
    supervisor.run()
    lying = tools(tmp_path).__class__(**{**tools(tmp_path).__dict__, "execution_modes": REAL})
    with pytest.raises(SupervisorIntegrityError):
        Supervisor.open(store=RunStore(tmp_path / "results"), run_id="sup-run", provider=ActionScript([]),
                        tools=lying, now=now)


def test_guardrail_decisions_are_rendered(tmp_path):
    supervisor = start(tmp_path, ActionScript([("HARMONISE",), *happy_script()]))
    supervisor.run()
    report, html, markdown = outputs(supervisor)
    assert [d["result"] for d in report.decisions][:2] == ["BLOCKED", "PASS"]
    assert '<span class="badge bad">BLOCK</span>' in html and "G2_LEGAL_TRANSITION" in html
    assert "deterministic policy (single legal action)" in html
    assert "| 1 | scripted (scripted-fixture) | HARMONISE | BLOCK | G2_LEGAL_TRANSITION | BLOCKED |" in markdown
    assert len(report.decisions) == supervisor.state.step


def test_hashes_are_rendered_and_match_files(completed):
    report, html, markdown = outputs(completed)
    for artifact in report.artifacts:
        assert artifact.sha256 in html and artifact.sha256 in markdown
    assert report.input["sha256"] == file_sha256(completed._run.path.parent.parent / "inputs" / "summary.tsv")
    log = report.provenance["decision_log"]
    assert log["chain_verified"] and log["head_state_matches"]
    assert report.artifact_verification["failed"] == []


def test_human_review_status_is_rendered(tmp_path):
    supervisor = start(tmp_path, ActionScript([("RESOLVE_BUILD",), ("REQUEST_HUMAN_REVIEW",), *happy_script()]),
                       tool_set=tools(tmp_path, build=FakeBuildResolver(["AMBIGUOUS", "RESOLVED"])))
    supervisor.run()
    supervisor.resume(decide(supervisor, ReviewDecisionKind.PROVIDE_NEW_INPUT, new_inputs=[metadata_artifact(tmp_path)]))
    report, html, _ = outputs(supervisor)
    assert report.human_review["events"] == 1
    assert "sup-run:review-001" in html and "PROVIDE_NEW_INPUT" in html and "reviewer.alice" in html
    assert "human reviewer reviewer.alice" in html


def test_no_review_is_stated_explicitly(completed):
    _, html, _ = outputs(completed)
    assert "No human review was requested in this run." in html


def test_dynamic_strings_are_html_escaped(tmp_path, monkeypatch):
    hostile = '<script>alert("x")</script> & \'q\''
    original = inputs

    def hostile_inputs(path, **kwargs):
        return original(path, **kwargs).model_copy(update={"evidence_phenotype": hostile})

    monkeypatch.setattr("tests.supervisor_helpers.inputs", hostile_inputs)
    supervisor = start(tmp_path, ActionScript(happy_script()))
    supervisor.run()
    _, html, _ = outputs(supervisor)
    assert "<script" not in html
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; &#x27;q&#x27;" in html


def test_model_generated_html_cannot_be_injected(tmp_path):
    payload = '<img src=x onerror=alert(1)><a href="https://evil.example">x</a>'
    script = [(action, {"reason": payload}) for (action,) in happy_script()]
    supervisor = start(tmp_path, ActionScript(script))
    supervisor.run()
    report, html, markdown = outputs(supervisor)
    for text in (html, markdown, report.model_dump_json()):
        assert "onerror" not in text and "evil.example" not in text


def test_html_is_standalone(completed):
    _, html, _ = outputs(completed)
    for forbidden in ("<script", "src=", "href=", "@import", "http://", "https://", "<link"):
        assert forbidden not in html


def test_literature_section_states_its_limits(completed):
    report, html, _ = outputs(completed)
    lit = report.literature_retrieval
    assert [t["gene"] for t in lit["selected_targets"]] == ["GENE1", "GENE2"]
    assert lit["results_by_source"] == {"EUROPE_PMC": 4, "PUBMED": 2} and lit["unique_evidence_items"] == 2
    assert LITERATURE_STATEMENT in html and "top-n-ranked-genes@1.2.0" in html


def test_report_generation_does_not_modify_scientific_artifacts(completed):
    state = completed.state
    files = sorted(p for p in completed._run.path.rglob("*") if p.is_file())
    before = {p: file_sha256(p) for p in files}
    for _ in range(2):
        render_html(build_report(state, kind="FINAL", generated_at=now(), run_dir=completed._run.path))
    assert {p: file_sha256(p) for p in files} == before
    assert sorted(p for p in completed._run.path.rglob("*") if p.is_file()) == files
    report, _, _ = outputs(completed)
    assert report.artifact_verification == {"checked": len(state.artifacts), "failed": []}
    assert RunStore(completed._run.path.parent).verify("sup-run") == []


def test_policy_is_unchanged_by_reporting():
    assert policy().max_steps == 12



# -- gate verdict consistency (stored verdict vs its own numbers) ---------------------------------------
def test_default_fixture_gate_is_consistent_and_renders_pass(completed):
    report, html, markdown = outputs(completed)
    gate = report.harmonisation["dl003_drop_gate"]
    assert gate["consistency"]["status"] == "CONSISTENT" and gate["requires_review"] is False
    assert f'<span class="badge ok">PASS</span> fraction {gate["excluded_fraction"]} (limit 0.5)' in html
    assert "- DL-003 drop gate: PASS" in markdown and "INCONSISTENT" not in html


def test_gate_contradicted_by_its_numbers_renders_inconsistent_with_a_warning(tmp_path):
    from gwas_agentic_ai.contracts.enums import AgentActionName
    from gwas_agentic_ai.contracts.supervisor import ReviewDecisionKind
    from tests.supervisor_helpers import INCONSISTENT_DROP_GATE, FakeHarmoniser

    harmoniser = FakeHarmoniser(qc_gates={"drop_gate": INCONSISTENT_DROP_GATE})
    supervisor = start(tmp_path, ActionScript([(a,) for a in ("RESOLVE_BUILD", "HARMONISE", "VALIDATE_HARMONISATION",
                                                         "REQUEST_HUMAN_REVIEW")]),
                       tool_set=tools(tmp_path, harmoniser=harmoniser))
    supervisor.run()
    supervisor.resume(decide(supervisor, ReviewDecisionKind.STOP))
    report, html, markdown = outputs(supervisor)
    gate = report.harmonisation["dl003_drop_gate"]
    assert gate["consistency"]["status"] == "INCONSISTENT"
    assert '<span class="badge bad">INCONSISTENT</span> fraction 0.33 (limit 0.05)' in html
    assert "contradicts its own numbers" in html and "- DL-003 drop gate: INCONSISTENT" in markdown
    assert any(w.startswith("DL-003 drop gate INCONSISTENT") for w in report.warnings)
    assert AgentActionName.VALIDATE_HARMONISATION.value in json.dumps(report.workflow)
