from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.agent import HumanReviewReason
from gwas_agentic_ai.contracts.supervisor import (
    HumanReviewDecisionV1,
    ReviewDecisionKind,
    ReviewGate,
    TerminalReason,
    WorkflowStage,
)
from gwas_agentic_ai.provenance.run_store import RunStore
from gwas_agentic_ai.supervisor import Supervisor
from gwas_agentic_ai.supervisor.errors import ReviewDecisionError, SupervisorIntegrityError
from gwas_agentic_ai.supervisor.state import state_sha256
from tests.supervisor_helpers import (
    ActionScript,
    FakeBuildResolver,
    FakeHarmoniser,
    actions_taken,
    decide,
    metadata_artifact,
    now,
    start,
    tools,
)

AFTER_BUILD = [("HARMONISE",), ("VALIDATE_HARMONISATION",), ("RUN_POST_GWAS",), ("SEARCH_LITERATURE",),
               ("GENERATE_REPORT",)]


def paused_on_build(tmp_path, script=None):
    build = FakeBuildResolver(["AMBIGUOUS", "RESOLVED"])
    supervisor = start(tmp_path, ActionScript(script or [("RESOLVE_BUILD",), ("REQUEST_HUMAN_REVIEW",),
                                                         ("RESOLVE_BUILD",), *AFTER_BUILD]),
                       tool_set=tools(tmp_path, build=build))
    result = supervisor.run()
    return supervisor, build, result


def test_build_ambiguity_pauses_with_only_new_input_or_stop(tmp_path):
    supervisor, _, result = paused_on_build(tmp_path)
    assert result.paused and supervisor.state.stage == WorkflowStage.AWAITING_HUMAN_REVIEW
    pending = supervisor.state.pending_review
    assert pending.gate == ReviewGate.BUILD_GATE
    assert pending.request.reason == HumanReviewReason.AMBIGUOUS_BUILD
    assert [o.option_id for o in pending.request.options] == ["PROVIDE_NEW_INPUT", "STOP"]
    assert pending.request.requested_by == "supervisor:controller"
    persisted = json.loads((supervisor.supervisor_dir / "review_request.json").read_text())
    assert persisted["review_id"] == pending.request.review_id


def test_build_ambiguity_cannot_be_approved_away(tmp_path):
    supervisor, _, _ = paused_on_build(tmp_path)
    with pytest.raises(ReviewDecisionError):
        supervisor.resume(decide(supervisor, ReviewDecisionKind.APPROVE_CONTINUE))


def test_new_reviewed_input_reruns_the_deterministic_resolver(tmp_path):
    supervisor, build, _ = paused_on_build(tmp_path)
    metadata = metadata_artifact(tmp_path)
    result = supervisor.resume(decide(supervisor, ReviewDecisionKind.PROVIDE_NEW_INPUT, new_inputs=[metadata]))
    assert result.terminal_reason == TerminalReason.WORKFLOW_COMPLETE
    assert build.requests[-1].metadata_path == tmp_path / "inputs" / "build-metadata-1.yaml"
    assert supervisor.state.actions[2].input_artifact_ids == ["summary-1", "build-metadata-1"]
    assert actions_taken(supervisor).count("RESOLVE_BUILD") == 2


def test_reviewer_stop_terminates(tmp_path):
    supervisor, _, _ = paused_on_build(tmp_path)
    result = supervisor.resume(decide(supervisor, ReviewDecisionKind.STOP))
    assert (result.stage, result.terminal_reason) == (WorkflowStage.STOPPED_BY_REVIEWER, TerminalReason.REVIEWER_STOP)
    assert (result.run_dir / ".finalized").exists()


def test_stale_paused_state_hash_is_rejected(tmp_path):
    supervisor, _, _ = paused_on_build(tmp_path)
    with pytest.raises(ReviewDecisionError):
        supervisor.resume(decide(supervisor, ReviewDecisionKind.STOP, paused_state_sha256="0" * 64))


def test_decision_must_reference_the_pending_request(tmp_path):
    supervisor, _, _ = paused_on_build(tmp_path)
    with pytest.raises(ReviewDecisionError):
        supervisor.resume(decide(supervisor, ReviewDecisionKind.STOP, review_id="sup-run:review-999"))


def test_supervisor_or_model_cannot_be_the_reviewer(tmp_path):
    supervisor, _, _ = paused_on_build(tmp_path)
    acting = supervisor.state.actions[0].requested_by
    with pytest.raises(ValidationError):
        decide(supervisor, ReviewDecisionKind.STOP, reviewer_id=acting)
    with pytest.raises(ValidationError):
        decide(supervisor, ReviewDecisionKind.STOP, reviewer_id="model:any-model")


def test_new_input_must_have_the_policy_role_and_verified_bytes(tmp_path):
    supervisor, _, _ = paused_on_build(tmp_path)
    wrong_role = metadata_artifact(tmp_path).model_copy(update={"role": "ld_panel"})
    with pytest.raises(ReviewDecisionError):
        supervisor.resume(decide(supervisor, ReviewDecisionKind.PROVIDE_NEW_INPUT, new_inputs=[wrong_role]))
    altered = metadata_artifact(tmp_path).model_copy(update={"sha256": "f" * 64})
    with pytest.raises(ReviewDecisionError):
        supervisor.resume(decide(supervisor, ReviewDecisionKind.PROVIDE_NEW_INPUT, new_inputs=[altered]))


def test_procedural_drop_gate_can_be_approved_and_is_scoped(tmp_path):
    script = [("RESOLVE_BUILD",), ("HARMONISE",), ("VALIDATE_HARMONISATION",), ("REQUEST_HUMAN_REVIEW",),
              ("RUN_POST_GWAS",), ("SEARCH_LITERATURE",), ("GENERATE_REPORT",)]
    supervisor = start(tmp_path, ActionScript(script), tool_set=tools(tmp_path, harmoniser=FakeHarmoniser(drop_review=True)))
    assert supervisor.run().paused
    assert supervisor.state.pending_review.gate == ReviewGate.HARMONISATION_DROP_GATE
    assert [o.option_id for o in supervisor.state.pending_review.request.options] == ["APPROVE_CONTINUE", "STOP"]
    result = supervisor.resume(decide(supervisor, ReviewDecisionKind.APPROVE_CONTINUE))
    assert result.terminal_reason == TerminalReason.WORKFLOW_COMPLETE
    grant = supervisor.state.approvals[0]
    assert grant.gate == ReviewGate.HARMONISATION_DROP_GATE and grant.reviewer_id == "reviewer.alice"
    assert grant.artifact_ids == supervisor.state.stage_results[2].artifact_ids and len(grant.artifact_ids) == 4


def test_reference_mismatch_gate_offers_only_stop(tmp_path):
    script = [("RESOLVE_BUILD",), ("HARMONISE",), ("VALIDATE_HARMONISATION",), ("REQUEST_HUMAN_REVIEW",)]
    supervisor = start(tmp_path, ActionScript(script),
                       tool_set=tools(tmp_path, harmoniser=FakeHarmoniser(drop_review=True, mismatch_review=True)))
    supervisor.run()
    pending = supervisor.state.pending_review
    assert pending.gate == ReviewGate.HARMONISATION_REFERENCE_MISMATCH_GATE
    assert pending.allowed_decisions == [ReviewDecisionKind.STOP]


def test_pause_survives_process_restart_and_resumes(tmp_path):
    supervisor, _, _ = paused_on_build(tmp_path)
    decision = decide(supervisor, ReviewDecisionKind.PROVIDE_NEW_INPUT, new_inputs=[metadata_artifact(tmp_path)])
    reopened = Supervisor.open(store=RunStore(tmp_path / "results"), run_id=supervisor.state.run_id,
                               provider=ActionScript([("RESOLVE_BUILD",), *AFTER_BUILD]),
                               tools=tools(tmp_path, build=FakeBuildResolver(["RESOLVED"])), now=now)
    assert reopened.resume(decision).stage == WorkflowStage.COMPLETED


def test_tampered_paused_state_is_detected_on_reopen(tmp_path):
    supervisor, _, _ = paused_on_build(tmp_path)
    path = supervisor.supervisor_dir / "state.json"
    payload = json.loads(path.read_text())
    payload["approvals"] = [{"gate": "BUILD_GATE", "review_id": "x", "decision_id": "y", "reviewer_id": "z"}]
    path.write_text(json.dumps(payload))
    with pytest.raises(SupervisorIntegrityError):
        Supervisor.open(store=RunStore(tmp_path / "results"), run_id=supervisor.state.run_id,
                        provider=ActionScript([]), tools=tools(tmp_path), now=now)


def test_decision_cannot_be_applied_twice(tmp_path):
    script = [("REQUEST_HUMAN_REVIEW",), ("REQUEST_HUMAN_REVIEW",)]
    supervisor = start(tmp_path, ActionScript(script))
    supervisor.run()
    first = decide(supervisor, ReviewDecisionKind.APPROVE_CONTINUE)
    supervisor.resume(first)
    assert supervisor.state.stage == WorkflowStage.AWAITING_HUMAN_REVIEW
    with pytest.raises(ReviewDecisionError):
        supervisor.resume(first.model_copy(update={"review_id": supervisor.state.pending_review.request.review_id,
                                                   "paused_state_sha256": state_sha256(supervisor.state)}))
