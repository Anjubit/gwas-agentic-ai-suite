from __future__ import annotations

import pytest

from gwas_agentic_ai.contracts.agent import AgentActionV1, AgentObservationV1, ObservationStatus
from gwas_agentic_ai.contracts.base import ProvenanceLinkV1
from gwas_agentic_ai.contracts.enums import AgentActionName
from gwas_agentic_ai.contracts.supervisor import (
    DecisionKind,
    ReviewGate,
    StageGateStatus,
    StageResultV1,
    SupervisorGuardrailDecisionV1,
    SupervisorVerdict,
    TerminalReason,
    WorkflowStage,
)
from gwas_agentic_ai.supervisor.errors import SupervisorIntegrityError, SupervisorStateError
from gwas_agentic_ai.supervisor.state import StepOutcome, apply_step, state_sha256
from tests.supervisor_helpers import base_state, now, policy, ref

POLICY = policy()


def action(name: AgentActionName, sequence: int = 1, ids=None) -> AgentActionV1:
    return AgentActionV1(action_id=f"run:step-{sequence:03d}", run_id="run", sequence=sequence, action=name,
                         requested_by="supervisor:test", reason="r", input_contract="x",
                         input_artifact_ids=ids or [], selected_at=now())


def observation(act: AgentActionV1, status=ObservationStatus.SUCCEEDED, retryable=False) -> AgentObservationV1:
    return AgentObservationV1(observation_id=f"{act.action_id}:observation", run_id="run", action_id=act.action_id,
                              status=status, retryable=retryable, started_at=now(), finished_at=now(),
                              provenance=ProvenanceLinkV1(run_id="run", recorded_at=now()))


def allow() -> SupervisorGuardrailDecisionV1:
    return SupervisorGuardrailDecisionV1(verdict=SupervisorVerdict.ALLOW, rule_id="ALLOW", policy_version="p", reason="ok")


def build_outcome(gate=StageGateStatus.PASSED, gate_key=None, status=ObservationStatus.SUCCEEDED) -> StepOutcome:
    act = action(AgentActionName.RESOLVE_BUILD, ids=["summary-1"])
    obs = observation(act, status)
    return StepOutcome(
        DecisionKind.PROVIDER_PROPOSAL, action=act, guardrail=allow(), observation=obs,
        produced=(("build_resolution", ref("build-1", "b")),),
        stage_result=StageResultV1(action=act.action, observation_id=obs.observation_id, gate=gate, gate_key=gate_key,
                                   rule_id="R", reason="r", artifact_ids=["build-1"]),
    )


def test_transition_is_pure():
    state = base_state()
    snapshot = state.model_dump(mode="json")
    apply_step(state, build_outcome(), POLICY)
    assert state.model_dump(mode="json") == snapshot


def test_passed_stage_advances_and_registers_artifacts():
    new = apply_step(base_state(), build_outcome(), POLICY)
    assert new.stage == WorkflowStage.BUILD_RESOLVED
    assert new.current_roles["build_resolution"] == "build-1"
    assert new.step == 1 and new.open_gate is None


def test_review_gate_opens_without_advancing():
    new = apply_step(base_state(), build_outcome(StageGateStatus.HUMAN_REVIEW, ReviewGate.BUILD_GATE,
                                                 ObservationStatus.NEEDS_HUMAN_REVIEW), POLICY)
    assert new.stage == WorkflowStage.INITIALISED
    assert new.open_gate is not None and new.open_gate.gate_key == ReviewGate.BUILD_GATE


def test_stop_gate_opens_without_advancing():
    new = apply_step(base_state(), build_outcome(StageGateStatus.STOP, status=ObservationStatus.BLOCKED), POLICY)
    assert new.stage == WorkflowStage.INITIALISED and new.open_gate.gate == StageGateStatus.STOP


def test_terminal_reason_sets_terminal_stage_and_freezes_state():
    act = action(AgentActionName.STOP)
    new = apply_step(base_state(), StepOutcome(DecisionKind.PROVIDER_PROPOSAL, action=act, guardrail=allow(),
                                               terminal_reason=TerminalReason.AGENT_STOP), POLICY)
    assert new.stage == WorkflowStage.STOPPED_BY_AGENT
    with pytest.raises(SupervisorStateError):
        apply_step(new, StepOutcome(DecisionKind.PROVIDER_PROPOSAL), POLICY)


def test_passed_result_must_match_pipeline_position():
    state = base_state().model_copy(update={"stage": WorkflowStage.HARMONISED})
    with pytest.raises(SupervisorStateError):
        apply_step(state, build_outcome(), POLICY)


def test_artifact_id_cannot_be_rebound_to_new_bytes():
    outcome = StepOutcome(DecisionKind.PROVIDER_PROPOSAL, produced=(("summary_statistics", ref("summary-1", "f")),))
    with pytest.raises(SupervisorIntegrityError):
        apply_step(base_state(), outcome, POLICY)


def test_block_increments_consecutive_blocks_and_success_resets():
    blocked = SupervisorGuardrailDecisionV1(verdict=SupervisorVerdict.BLOCK, rule_id="G2", policy_version="p", reason="x")
    state = apply_step(base_state(), StepOutcome(DecisionKind.PROVIDER_PROPOSAL,
                                                 action=action(AgentActionName.HARMONISE), guardrail=blocked), POLICY)
    assert state.counters.consecutive_blocks == 1
    state = apply_step(state, build_outcome(), POLICY)
    assert state.counters.consecutive_blocks == 0


def test_tool_failures_accumulate_and_reset_on_success():
    act = action(AgentActionName.RESOLVE_BUILD, ids=["summary-1"])
    failed = StepOutcome(DecisionKind.PROVIDER_PROPOSAL, action=act, guardrail=allow(),
                         observation=observation(act, ObservationStatus.FAILED, retryable=True))
    state = apply_step(apply_step(base_state(), failed, POLICY), failed, POLICY)
    assert state.counters.tool_failures == {"RESOLVE_BUILD": 2}
    assert state.counters.identical_action_streak == 2
    assert apply_step(state, build_outcome(), POLICY).counters.tool_failures == {}


def test_state_hash_changes_with_every_step():
    state = base_state()
    assert state_sha256(state) != state_sha256(apply_step(state, build_outcome(), POLICY))


def test_step_advances_exactly_one_decision_and_is_a_no_op_when_paused(tmp_path):
    from gwas_agentic_ai.supervisor.decision_log import verify_decision_log
    from tests.supervisor_helpers import ActionScript, start

    supervisor = start(tmp_path, ActionScript([("RESOLVE_BUILD",), ("REQUEST_HUMAN_REVIEW",)]))
    log = supervisor.supervisor_dir / "decisions.jsonl"
    supervisor.step()
    assert len(verify_decision_log(log)) == 1 and supervisor.state.stage.value == "BUILD_RESOLVED"
    assert supervisor.step().paused and len(verify_decision_log(log)) == 2
    supervisor.step()
    assert len(verify_decision_log(log)) == 2
