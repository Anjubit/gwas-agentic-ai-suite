from __future__ import annotations

import pytest

from gwas_agentic_ai.contracts.agent import AgentActionV1
from gwas_agentic_ai.contracts.enums import AgentActionName as A
from gwas_agentic_ai.contracts.supervisor import (
    ApprovalGrantV1,
    EndpointClassification,
    ReviewGate,
    StageGateStatus,
    StageResultV1,
    SupervisorCountersV1,
    SupervisorVerdict,
    TerminalReason,
    WorkflowStage,
)
from gwas_agentic_ai.guardrails.supervisor import evaluate, pre_decision
from gwas_agentic_ai.supervisor.artifacts import artifact_ref, verify_artifact
from tests.supervisor_helpers import base_state, now, policy, ref

POLICY = policy()


def act(name: A, ids=None, parameters=None) -> AgentActionV1:
    return AgentActionV1(action_id="run:step-001", run_id="run", sequence=1, action=name,
                         requested_by="supervisor:test", reason="r", input_contract="x",
                         input_artifact_ids=ids if ids is not None else [], parameters=parameters or {},
                         selected_at=now())


def no_verify(_ref):
    return None


def real_state(tmp_path):
    path = tmp_path / "summary.tsv"
    path.write_text("SNP\tP\nrs1\t0.1\n", encoding="utf-8")
    summary = artifact_ref(path, artifact_id="summary-1", role="summary_statistics")
    return base_state().model_copy(update={"artifacts": {"summary-1": summary}}), path


def test_allows_the_legal_first_action(tmp_path):
    state, _ = real_state(tmp_path)
    decision = evaluate(state, act(A.RESOLVE_BUILD, ["summary-1"]), POLICY, verify=verify_artifact)
    assert decision.verdict == SupervisorVerdict.ALLOW


def test_g1_blocks_non_allowlisted_action():
    decision = evaluate(base_state(), act(A.ACQUIRE_INPUT), POLICY, verify=no_verify)
    assert (decision.verdict, decision.rule_id) == (SupervisorVerdict.BLOCK, "G1_ACTION_ALLOWLIST")


def test_g2_blocks_illegal_transition():
    decision = evaluate(base_state(), act(A.HARMONISE, ["summary-1"]), POLICY, verify=no_verify)
    assert (decision.verdict, decision.rule_id) == (SupervisorVerdict.BLOCK, "G2_LEGAL_TRANSITION")


@pytest.mark.parametrize("parameters", [{"genome_build": "GRCh38"}, {"p1": 5e-8}, {"ld_panel": "EUR"},
                                        {"flip_alleles": True}])
def test_g3_blocks_supplied_scientific_parameters(parameters):
    decision = evaluate(base_state(), act(A.RESOLVE_BUILD, ["summary-1"], parameters), POLICY, verify=no_verify)
    assert (decision.verdict, decision.rule_id) == (SupervisorVerdict.BLOCK, "G3_NO_SUPPLIED_PARAMETERS")


def test_g4_blocks_fabricated_artifact():
    decision = evaluate(base_state(), act(A.RESOLVE_BUILD, ["summary-999"]), POLICY, verify=no_verify)
    assert (decision.verdict, decision.rule_id) == (SupervisorVerdict.BLOCK, "G4_ARTIFACT_REFERENCE")


def test_g4_blocks_incomplete_or_stale_references():
    decision = evaluate(base_state(), act(A.RESOLVE_BUILD, []), POLICY, verify=no_verify)
    assert decision.rule_id == "G4_ARTIFACT_REFERENCE"


def test_g5_hash_mismatch_stops(tmp_path):
    state, path = real_state(tmp_path)
    path.write_text("SNP\tP\nrs1\t0.2\n", encoding="utf-8")
    decision = evaluate(state, act(A.RESOLVE_BUILD, ["summary-1"]), POLICY, verify=verify_artifact)
    assert decision.verdict == SupervisorVerdict.STOP
    assert decision.terminal_reason == TerminalReason.INTEGRITY_FAILURE


def _after_build(gate=StageGateStatus.PASSED, gate_key=None, **updates):
    state = base_state()
    artifacts = {**state.artifacts, "build-1": ref("build-1")}
    result = StageResultV1(action=A.RESOLVE_BUILD, observation_id="o", gate=gate, gate_key=gate_key,
                           rule_id="R", reason="r", artifact_ids=["build-1"])
    return state.model_copy(update={
        "stage": WorkflowStage.BUILD_RESOLVED, "artifacts": artifacts,
        "current_roles": {**state.current_roles, "build_resolution": "build-1"},
        "stage_results": [result], **updates,
    })


def test_g6_blocks_when_prerequisite_never_completed():
    state = _after_build().model_copy(update={"stage_results": []})
    decision = evaluate(state, act(A.HARMONISE, ["summary-1", "build-1"]), POLICY, verify=no_verify)
    assert (decision.verdict, decision.rule_id) == (SupervisorVerdict.BLOCK, "G6_PREREQUISITE_STAGE")


def test_g6_blocks_after_a_stop_gate():
    state = _after_build(StageGateStatus.STOP)
    decision = evaluate(state, act(A.HARMONISE, ["summary-1", "build-1"]), POLICY, verify=no_verify)
    assert decision.rule_id == "G6_PREREQUISITE_STAGE"


def test_g8_unapproved_review_gate_requires_human_review():
    state = _after_build(StageGateStatus.HUMAN_REVIEW, ReviewGate.HARMONISATION_DROP_GATE)
    decision = evaluate(state, act(A.HARMONISE, ["summary-1", "build-1"]), POLICY, verify=no_verify)
    assert (decision.verdict, decision.rule_id) == (SupervisorVerdict.HUMAN_REVIEW, "G8_APPROVAL_REQUIRED")


def test_g8_external_approval_on_the_same_artifacts_allows():
    grant = ApprovalGrantV1(gate=ReviewGate.HARMONISATION_DROP_GATE, review_id="r", decision_id="d",
                            reviewer_id="reviewer.alice", artifact_ids=["build-1"])
    state = _after_build(StageGateStatus.HUMAN_REVIEW, ReviewGate.HARMONISATION_DROP_GATE, approvals=[grant])
    decision = evaluate(state, act(A.HARMONISE, ["summary-1", "build-1"]), POLICY, verify=no_verify)
    assert decision.verdict == SupervisorVerdict.ALLOW


def test_open_gate_blocks_scientific_actions():
    gate = StageResultV1(action=A.RESOLVE_BUILD, observation_id="o", gate=StageGateStatus.HUMAN_REVIEW,
                         gate_key=ReviewGate.BUILD_GATE, rule_id="R", reason="r")
    state = base_state().model_copy(update={"open_gate": gate})
    assert evaluate(state, act(A.RESOLVE_BUILD, ["summary-1"]), POLICY, verify=no_verify).verdict == SupervisorVerdict.BLOCK
    assert evaluate(state, act(A.REQUEST_HUMAN_REVIEW), POLICY, verify=no_verify).verdict == SupervisorVerdict.ALLOW


def test_g10_tool_retry_limit_requires_review():
    state = base_state().model_copy(update={"counters": SupervisorCountersV1(tool_failures={"RESOLVE_BUILD": 3})})
    decision = evaluate(state, act(A.RESOLVE_BUILD, ["summary-1"]), POLICY, verify=no_verify)
    assert (decision.verdict, decision.review_gate) == (SupervisorVerdict.HUMAN_REVIEW, ReviewGate.REPEATED_TOOL_FAILURE)


def test_g9_repeated_identical_action_requires_review():
    counters = SupervisorCountersV1(identical_action_streak=3, last_action_signature="RESOLVE_BUILD|summary-1")
    state = base_state().model_copy(update={"counters": counters})
    decision = evaluate(state, act(A.RESOLVE_BUILD, ["summary-1"]), POLICY, verify=no_verify)
    assert (decision.verdict, decision.review_gate) == (SupervisorVerdict.HUMAN_REVIEW, ReviewGate.REPEATED_ACTION)


def test_g11_step_budget_stops_before_any_provider_call():
    state = base_state().model_copy(update={"step": POLICY.max_steps})
    decision = pre_decision(state, POLICY, EndpointClassification.IN_PROCESS)
    assert decision.terminal_reason == TerminalReason.STEP_BUDGET_EXHAUSTED


def test_g14_cloud_provider_requires_explicit_approval():
    decision = pre_decision(base_state(), POLICY, EndpointClassification.CLOUD)
    assert decision.terminal_reason == TerminalReason.CLOUD_NOT_APPROVED
    approved = policy(allow_cloud=True, cloud_approval_reference="ethics-approval-2026-001")
    assert pre_decision(base_state(), approved, EndpointClassification.CLOUD) is None


def test_local_and_in_process_providers_pass_pre_decision():
    assert pre_decision(base_state(), POLICY, EndpointClassification.LOCAL) is None
