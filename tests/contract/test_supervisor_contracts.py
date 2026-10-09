from __future__ import annotations

import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.enums import AgentActionName
from gwas_agentic_ai.contracts.supervisor import (
    EvidenceTargetPolicyV1,
    HumanReviewDecisionV1,
    ReviewDecisionKind,
    ReviewGate,
    SupervisorDecisionRecordV1,
    SupervisorPolicyV1,
    SupervisorProposalV1,
    SupervisorStateV1,
    WorkflowStage,
)
from gwas_agentic_ai.supervisor.hashing import canonical_sha256
from tests.supervisor_helpers import metadata_artifact, now, policy


def _decision(**overrides) -> dict:
    return {
        "decision_id": "decision-1", "review_id": "run:review-001", "run_id": "run",
        "decision": "STOP", "reviewer_id": "reviewer.alice", "decided_at": now(),
        "rationale": "insufficient evidence", "paused_state_sha256": "a" * 64, **overrides,
    }


def test_proposal_accepts_only_bounded_fields():
    proposal = SupervisorProposalV1(action=AgentActionName.RESOLVE_BUILD, input_artifact_ids=["summary-1"],
                                    reason="first stage")
    assert proposal.schema_version == "supervisor_proposal.v1"


@pytest.mark.parametrize("field", ["parameters", "command", "genome_build", "decision", "path", "url", "threshold"])
def test_proposal_rejects_any_extra_field(field):
    with pytest.raises(ValidationError):
        SupervisorProposalV1.model_validate({"action": "RESOLVE_BUILD", "reason": "x", field: "value"})


@pytest.mark.parametrize("reference", ["/etc/passwd", "../outputs/x", "https://example.org/a", "a b", ""])
def test_proposal_rejects_paths_urls_and_free_text_references(reference):
    with pytest.raises(ValidationError):
        SupervisorProposalV1(action=AgentActionName.RESOLVE_BUILD, input_artifact_ids=[reference], reason="x")


def test_proposal_review_reason_only_with_review_request():
    with pytest.raises(ValidationError):
        SupervisorProposalV1(action=AgentActionName.STOP, reason="x", review_reason="AMBIGUOUS_BUILD")


def test_proposal_reason_is_bounded():
    with pytest.raises(ValidationError):
        SupervisorProposalV1(action=AgentActionName.STOP, reason="x" * 501)


def test_proposal_rejects_wrong_schema_version():
    with pytest.raises(ValidationError):
        SupervisorProposalV1(schema_version="supervisor_proposal.v2", action=AgentActionName.STOP, reason="x")


def test_committed_policy_validates():
    loaded = policy()
    assert loaded.max_steps == 12 and loaded.allow_cloud is False


@pytest.mark.parametrize("action", ["ACQUIRE_INPUT", "INSPECT_INPUT", "DISCOVER_STUDIES", "SYNTHESISE_EVIDENCE"])
def test_policy_rejects_phase3_prohibited_actions(action):
    with pytest.raises(ValidationError):
        policy(allowed_actions=[*policy().allowed_actions, action])


def test_policy_requires_stop_and_review():
    with pytest.raises(ValidationError):
        policy(allowed_actions=[item for item in policy().allowed_actions if item != AgentActionName.STOP])


@pytest.mark.parametrize("gate", [ReviewGate.BUILD_GATE, ReviewGate.HARMONISATION_REFERENCE_MISMATCH_GATE,
                                  ReviewGate.HARMONISATION_ESCALATION])
def test_policy_cannot_make_scientific_uncertainty_approvable(gate):
    gates = [item.model_dump(mode="python") for item in policy().review_gates]
    for item in gates:
        if item["gate"] == gate:
            item.update(allowed_decisions=["APPROVE_CONTINUE", "STOP"], new_input_role=None,
                        new_input_reentry_stage=None)
    with pytest.raises(ValidationError):
        policy(review_gates=gates)


def test_policy_must_define_every_review_gate():
    with pytest.raises(ValidationError):
        policy(review_gates=[item for item in policy().review_gates if item.gate != ReviewGate.AGENT_REQUESTED])


def test_policy_cloud_requires_recorded_approval():
    with pytest.raises(ValidationError):
        policy(allow_cloud=True)


def test_policy_identical_action_limit_exceeds_tool_retries():
    with pytest.raises(ValidationError):
        policy(max_identical_actions=2, max_tool_retries=2)


def test_evidence_target_template_is_bounded():
    with pytest.raises(ValidationError):
        EvidenceTargetPolicyV1(policy_id="p", policy_version="1", top_n=3, symbol_field="gene_symbol",
                               rank_field="rank", query_template="{gene} {path}", max_results_per_source=5)


@pytest.mark.parametrize("reviewer", ["supervisor:controller", "model:any", "provider:local", "llm", "AGENT:x",
                                      "system"])
def test_review_decision_rejects_supervisor_and_model_reviewers(reviewer):
    with pytest.raises(ValidationError):
        HumanReviewDecisionV1.model_validate(_decision(reviewer_id=reviewer))


def test_provide_new_input_requires_inputs(tmp_path):
    with pytest.raises(ValidationError):
        HumanReviewDecisionV1.model_validate(_decision(decision="PROVIDE_NEW_INPUT"))
    (tmp_path / "inputs").mkdir()
    accepted = HumanReviewDecisionV1.model_validate(
        _decision(decision="PROVIDE_NEW_INPUT", new_inputs=[metadata_artifact(tmp_path)]))
    assert accepted.decision == ReviewDecisionKind.PROVIDE_NEW_INPUT


def test_approval_cannot_carry_new_inputs(tmp_path):
    (tmp_path / "inputs").mkdir()
    with pytest.raises(ValidationError):
        HumanReviewDecisionV1.model_validate(_decision(decision="APPROVE_CONTINUE",
                                                       new_inputs=[metadata_artifact(tmp_path)]))


def _state(**overrides) -> dict:
    return {"run_id": "run", "policy_id": "p", "policy_version": "1", "policy_sha256": "a" * 64,
            "inputs_sha256": "b" * 64, "execution_modes": {"build_resolver": "FIXTURE", "harmonisation": "FIXTURE",
                                                           "postgwas": "FIXTURE", "evidence": "FIXTURE"}, **overrides}


def test_state_is_frozen_against_direct_mutation():
    state = SupervisorStateV1.model_validate(_state())
    with pytest.raises(ValidationError):
        state.stage = WorkflowStage.COMPLETED


def test_state_terminal_stage_requires_matching_reason():
    with pytest.raises(ValidationError):
        SupervisorStateV1.model_validate(_state(stage="COMPLETED"))
    with pytest.raises(ValidationError):
        SupervisorStateV1.model_validate(_state(stage="COMPLETED", terminal_reason="AGENT_STOP"))


def test_state_awaiting_review_requires_pending_review():
    with pytest.raises(ValidationError):
        SupervisorStateV1.model_validate(_state(stage="AWAITING_HUMAN_REVIEW"))


def test_state_hash_is_canonical_and_stable():
    first = SupervisorStateV1.model_validate(_state())
    second = SupervisorStateV1.model_validate_json(first.model_dump_json(indent=2))
    assert canonical_sha256(first) == canonical_sha256(second)


def test_decision_record_chain_start_is_explicit():
    record = {"run_id": "run", "sequence": 2, "step": 1, "recorded_at": now(), "decision_kind": "PROVIDER_PROPOSAL",
              "state_before_sha256": "a" * 64, "stage_before": "INITIALISED", "state_after_sha256": "b" * 64,
              "stage_after": "INITIALISED", "counters": {}}
    with pytest.raises(ValidationError):
        SupervisorDecisionRecordV1.model_validate(record)
    assert SupervisorDecisionRecordV1.model_validate({**record, "previous_record_sha256": "c" * 64}).sequence == 2


def test_policy_round_trip_is_byte_stable():
    loaded = policy()
    assert SupervisorPolicyV1.model_validate_json(loaded.model_dump_json()) == loaded
