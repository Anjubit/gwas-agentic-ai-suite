"""Controlled end-to-end Supervisor orchestration (fixtures + scripted provider).

This validates orchestration, guardrails, review and provenance. It is not biological validation.
"""

from __future__ import annotations

import json

from gwas_agentic_ai.contracts.agent import ObservationStatus
from gwas_agentic_ai.contracts.evidence import EvidenceBundleV2
from gwas_agentic_ai.contracts.supervisor import (
    DecisionKind,
    ReviewDecisionKind,
    ReviewGate,
    SupervisorReportV1,
    TerminalReason,
    WorkflowStage,
)
from gwas_agentic_ai.provenance.run_store import RunStore
from gwas_agentic_ai.supervisor.artifacts import load_contract, verify_artifact
from gwas_agentic_ai.supervisor.decision_log import read_records
from tests.supervisor_helpers import (
    PIPELINE,
    ActionScript,
    FakeBuildResolver,
    FakeHarmoniser,
    FakePostGWAS,
    actions_taken,
    decide,
    happy_script,
    metadata_artifact,
    policy,
    start,
    tools,
)


def records(supervisor):
    return read_records(supervisor.supervisor_dir / "decisions.jsonl")


def test_normal_workflow_completes_with_verified_artifacts(tmp_path):
    supervisor = start(tmp_path, ActionScript(happy_script()))
    result = supervisor.run()
    assert (result.stage, result.terminal_reason) == (WorkflowStage.COMPLETED, TerminalReason.WORKFLOW_COMPLETE)
    assert actions_taken(supervisor) == [*PIPELINE, "STOP"]
    assert all(o.status == ObservationStatus.SUCCEEDED for o in supervisor.state.observations)
    for ref in supervisor.state.artifacts.values():
        verify_artifact(ref)
    bundle = load_contract(supervisor.state.artifacts[supervisor.state.current_roles["evidence_bundle"]],
                           EvidenceBundleV2)
    assert bundle.schema_version == "evidence_bundle.v2" and {t.target_identifier for t in
                                                             bundle.evidence_request.targets} == {"GENE1", "GENE2"}
    report = load_contract(supervisor.state.artifacts[supervisor.state.current_roles["supervisor_report"]],
                           SupervisorReportV1)
    assert report.report_kind == "GENERATE_REPORT" and len(report.gate_results) == 5
    assert RunStore(tmp_path / "results").verify("sup-run") == []


def test_deterministic_top_n_evidence_targets_are_recorded(tmp_path):
    genes = [("E1", "LOW1", "5"), ("E2", "TOPB", "1"), ("E3", "TOPA", "1"), ("E4", "MID", "3"), ("E5", "X", "4")]
    supervisor = start(tmp_path, ActionScript(happy_script()), tool_set=tools(tmp_path, postgwas=FakePostGWAS(genes)))
    supervisor.run()
    search = next(o for o in supervisor.state.observations if o.action_id.endswith("005"))
    assert [t["gene"] for t in search.structured_result["selected_targets"]] == ["TOPA", "TOPB", "MID"]
    assert search.structured_result["selection_policy"] == "top-n-ranked-genes@1.2.0"
    assert [t["tool_rank"] for t in search.structured_result["selected_targets"]] == [1, 1, 3]


def test_illegal_action_is_blocked_then_the_run_recovers(tmp_path):
    supervisor = start(tmp_path, ActionScript([("HARMONISE",), *happy_script()]))
    assert supervisor.run().stage == WorkflowStage.COMPLETED
    first = records(supervisor)[0]
    assert first.guardrail.rule_id == "G2_LEGAL_TRANSITION" and first.observation is None


def test_repeated_illegal_actions_stop_as_non_convergent(tmp_path):
    supervisor = start(tmp_path, ActionScript([("GENERATE_REPORT",)] * 3))
    result = supervisor.run()
    assert result.terminal_reason == TerminalReason.AGENT_NON_CONVERGENT
    assert records(supervisor)[-1].guardrail.rule_id.endswith("G12_CONSECUTIVE_BLOCKS")


def test_unavailable_prerequisite_blocks_dependent_action(tmp_path):
    script = [*happy_script()[:4], ("SEARCH_LITERATURE",), ("STOP",)]
    supervisor = start(tmp_path, ActionScript(script),
                       tool_set=tools(tmp_path, postgwas=FakePostGWAS(ranking=False)))
    result = supervisor.run()
    blocked = records(supervisor)[4]
    assert blocked.available_actions == ["REQUEST_HUMAN_REVIEW", "STOP"]
    assert blocked.guardrail.rule_id == "G2_LEGAL_TRANSITION"
    assert result.terminal_reason == TerminalReason.AGENT_STOP


def test_retryable_tool_failure_is_retried_within_the_limit(tmp_path):
    script = [("RESOLVE_BUILD",), ("HARMONISE",), *happy_script()[1:]]
    supervisor = start(tmp_path, ActionScript(script), tool_set=tools(tmp_path, harmoniser=FakeHarmoniser(fail_times=1)))
    assert supervisor.run().stage == WorkflowStage.COMPLETED
    statuses = [o.status for o in supervisor.state.observations]
    assert statuses[1] == ObservationStatus.FAILED and supervisor.state.observations[1].retryable


def test_tool_retry_exhaustion_pauses_for_review(tmp_path):
    script = [("RESOLVE_BUILD",), *[("HARMONISE",)] * 4]
    supervisor = start(tmp_path, ActionScript(script), tool_set=tools(tmp_path, harmoniser=FakeHarmoniser(fail_times=9)))
    assert supervisor.run().paused
    assert supervisor.state.pending_review.gate == ReviewGate.REPEATED_TOOL_FAILURE
    assert records(supervisor)[-1].guardrail.rule_id == "G10_TOOL_RETRY_LIMIT"


def test_non_retryable_tool_failure_terminates(tmp_path):
    supervisor = start(tmp_path, ActionScript(happy_script()),
                       tool_set=tools(tmp_path, build=FakeBuildResolver(["RAISE_INPUT"])))
    result = supervisor.run()
    assert (result.stage, result.terminal_reason) == (WorkflowStage.FAILED, TerminalReason.TOOL_FAILURE)


def test_resolver_input_mutation_is_an_integrity_stop(tmp_path):
    supervisor = start(tmp_path, ActionScript(happy_script()),
                       tool_set=tools(tmp_path, build=FakeBuildResolver(["RAISE_MUTATION"])))
    assert supervisor.run().terminal_reason == TerminalReason.INTEGRITY_FAILURE


def test_build_contract_for_a_different_input_is_an_integrity_stop(tmp_path):
    supervisor = start(tmp_path, ActionScript(happy_script()),
                       tool_set=tools(tmp_path, build=FakeBuildResolver(["WRONG_INPUT_HASH"])))
    assert supervisor.run().terminal_reason == TerminalReason.INTEGRITY_FAILURE


def test_scientific_gate_failure_forces_stop_without_provider(tmp_path):
    provider = ActionScript([("RESOLVE_BUILD",)])
    supervisor = start(tmp_path, provider, tool_set=tools(tmp_path, build=FakeBuildResolver(["GRCH38"])))
    result = supervisor.run()
    assert result.terminal_reason == TerminalReason.SCIENTIFIC_GATE_STOP
    assert supervisor.state.stage_results[0].rule_id == "BUILD_TARGET_NOT_GRCH37"
    assert records(supervisor)[-1].decision_kind == DecisionKind.FORCED_SINGLE_ACTION
    assert len(provider.requests) == 1


def test_harmoniser_escalation_is_non_waivable_review(tmp_path):
    script = [("RESOLVE_BUILD",), ("HARMONISE",), ("REQUEST_HUMAN_REVIEW",)]
    supervisor = start(tmp_path, ActionScript(script), tool_set=tools(tmp_path, harmoniser=FakeHarmoniser(escalate=True)))
    supervisor.run()
    assert supervisor.state.pending_review.gate == ReviewGate.HARMONISATION_ESCALATION
    assert supervisor.state.pending_review.allowed_decisions == [ReviewDecisionKind.STOP]


def test_maximum_step_termination(tmp_path):
    supervisor = start(tmp_path, ActionScript(happy_script()), policy_obj=policy(max_steps=3))
    result = supervisor.run()
    assert result.terminal_reason == TerminalReason.STEP_BUDGET_EXHAUSTED
    assert actions_taken(supervisor) == PIPELINE[:3]


def test_agent_stop_is_not_reported_as_success(tmp_path):
    result = start(tmp_path, ActionScript([("RESOLVE_BUILD",), ("STOP",)])).run()
    assert (result.stage, result.terminal_reason) == (WorkflowStage.STOPPED_BY_AGENT, TerminalReason.AGENT_STOP)


def test_human_review_workflow_pauses_and_resumes_to_completion(tmp_path):
    script = [("RESOLVE_BUILD",), ("REQUEST_HUMAN_REVIEW",), *happy_script()]
    supervisor = start(tmp_path, ActionScript(script),
                       tool_set=tools(tmp_path, build=FakeBuildResolver(["AMBIGUOUS", "RESOLVED"])))
    paused = supervisor.run()
    assert paused.paused and not (paused.run_dir / ".finalized").exists()
    done = supervisor.resume(decide(supervisor, ReviewDecisionKind.PROVIDE_NEW_INPUT,
                                    new_inputs=[metadata_artifact(tmp_path)]))
    assert done.terminal_reason == TerminalReason.WORKFLOW_COMPLETE
    kinds = [r.decision_kind for r in records(supervisor)]
    assert DecisionKind.HUMAN_REVIEW_RESUME in kinds
    manifest = json.loads((supervisor.supervisor_dir / "run_manifest.json").read_text())
    assert manifest["human_interventions"][0]["decision"] == "PROVIDE_NEW_INPUT"
    report = (supervisor.supervisor_dir / "final_report.md").read_text()
    assert "PROVIDE_NEW_INPUT by reviewer.alice" in report
