from __future__ import annotations

import pytest

from gwas_agentic_ai.contracts.enums import AgentActionName as A
from gwas_agentic_ai.contracts.supervisor import (
    PHASE3_PROHIBITED_ACTIONS,
    StageGateStatus,
    StageResultV1,
    ReviewGate,
    TerminalReason,
    WorkflowStage,
)
from gwas_agentic_ai.supervisor.router import action_inputs, available_actions
from tests.supervisor_helpers import base_state, policy, ref

POLICY = policy()
ALL_ROLES = ["summary_statistics", "build_resolution", "harmonisation_manifest", "full_harmonisation",
             "analysis_ready", "harmonisation_qc_metrics", "postgwas_result", "gene_ranking"]


def at(stage: WorkflowStage, roles=ALL_ROLES, **updates):
    state = base_state()
    artifacts = {f"{role}-1": ref(f"{role}-1") for role in roles}
    return state.model_copy(update={"stage": stage, "artifacts": artifacts,
                                    "current_roles": {role: f"{role}-1" for role in roles}, **updates})


def test_workflow_starts_at_resolve_build():
    assert available_actions(base_state(), POLICY) == [A.RESOLVE_BUILD, A.REQUEST_HUMAN_REVIEW, A.STOP]


@pytest.mark.parametrize("stage,expected", [
    (WorkflowStage.BUILD_RESOLVED, A.HARMONISE),
    (WorkflowStage.HARMONISED, A.VALIDATE_HARMONISATION),
    (WorkflowStage.HARMONISATION_VALIDATED, A.RUN_POST_GWAS),
    (WorkflowStage.POST_GWAS_COMPLETE, A.SEARCH_LITERATURE),
    (WorkflowStage.EVIDENCE_RETRIEVED, A.GENERATE_REPORT),
])
def test_each_stage_offers_exactly_its_next_scientific_action(stage, expected):
    assert available_actions(at(stage), POLICY) == [expected, A.REQUEST_HUMAN_REVIEW, A.STOP]


def test_report_generated_has_single_legal_transition():
    assert available_actions(at(WorkflowStage.REPORT_GENERATED), POLICY) == [A.STOP]


def test_unavailable_prerequisite_removes_the_scientific_action():
    state = at(WorkflowStage.POST_GWAS_COMPLETE, roles=[r for r in ALL_ROLES if r != "gene_ranking"])
    assert available_actions(state, POLICY) == [A.REQUEST_HUMAN_REVIEW, A.STOP]


def _gate(gate: StageGateStatus):
    return StageResultV1(action=A.RESOLVE_BUILD, observation_id="o", gate=gate,
                         gate_key=ReviewGate.BUILD_GATE if gate == StageGateStatus.HUMAN_REVIEW else None,
                         rule_id="R", reason="r")


def test_open_review_gate_offers_only_review_or_stop():
    state = base_state().model_copy(update={"open_gate": _gate(StageGateStatus.HUMAN_REVIEW)})
    assert available_actions(state, POLICY) == [A.REQUEST_HUMAN_REVIEW, A.STOP]


def test_scientific_stop_gate_offers_only_stop():
    state = base_state().model_copy(update={"open_gate": _gate(StageGateStatus.STOP)})
    assert available_actions(state, POLICY) == [A.STOP]


def test_terminal_and_paused_states_offer_nothing():
    terminal = base_state().model_copy(update={"stage": WorkflowStage.STOPPED_BY_AGENT,
                                               "terminal_reason": TerminalReason.AGENT_STOP})
    assert available_actions(terminal, POLICY) == []
    assert available_actions(base_state().model_copy(update={"stage": WorkflowStage.AWAITING_HUMAN_REVIEW}),
                             POLICY) == []


@pytest.mark.parametrize("stage", list(WorkflowStage))
def test_prohibited_actions_are_never_available(stage):
    assert not set(available_actions(at(stage), POLICY)) & PHASE3_PROHIBITED_ACTIONS


def test_router_is_pure_and_deterministic():
    state = at(WorkflowStage.HARMONISED)
    snapshot = state.model_dump(mode="json")
    assert available_actions(state, POLICY) == available_actions(state, POLICY)
    assert state.model_dump(mode="json") == snapshot


def test_action_inputs_include_optional_reviewed_build_metadata():
    state = at(WorkflowStage.INITIALISED, roles=["summary_statistics", "build_metadata"])
    assert action_inputs(state, POLICY)["RESOLVE_BUILD"] == ["summary_statistics-1", "build_metadata-1"]
