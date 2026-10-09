"""Human review: deterministic request construction and fail-closed decision validation.

The provider can only *request* review. Decisions enter exclusively through Supervisor.resume(), are
bound to the paused-state SHA256, and must come from a non-reserved reviewer identity.
"""

from __future__ import annotations

from datetime import datetime

from gwas_agentic_ai.contracts.agent import HumanReviewReason, HumanReviewRequestV1, ReviewOptionV1
from gwas_agentic_ai.contracts.base import ArtifactRefV1, ProvenanceLinkV1
from gwas_agentic_ai.contracts.enums import AgentActionName
from gwas_agentic_ai.contracts.supervisor import (
    HumanReviewDecisionV1,
    PendingReviewV1,
    ReviewDecisionKind,
    ReviewGate,
    ReviewRequestedVia,
    SupervisorPolicyV1,
    SupervisorStateV1,
    WorkflowStage,
)

from .errors import ReviewDecisionError

CONTROLLER_IDENTITY = "supervisor:controller"

_OPTION_TEXT = {
    ReviewDecisionKind.APPROVE_CONTINUE: (
        "Approve continuing",
        "Record a scoped approval for this procedural gate on the listed artifacts; no scientific value changes.",
    ),
    ReviewDecisionKind.PROVIDE_NEW_INPUT: (
        "Provide new reviewed input",
        "Register a new checksummed input and re-run the deterministic stage that raised the gate.",
    ),
    ReviewDecisionKind.STOP: ("Stop the run", "Terminate without further scientific processing."),
}


def build_pending_review(
    *,
    state: SupervisorStateV1,
    policy: SupervisorPolicyV1,
    gate: ReviewGate,
    via: ReviewRequestedVia,
    summary: str,
    concerns_action: AgentActionName | None,
    gate_artifact_ids: list[str],
    requested_at: datetime,
    reason: HumanReviewReason | None = None,
) -> PendingReviewV1:
    gate_policy = policy.review_gate(gate)
    index = len(state.review_requests) + 1
    request = HumanReviewRequestV1(
        review_id=f"{state.run_id}:review-{index:03d}",
        run_id=state.run_id,
        reason=reason or gate_policy.reason,
        summary=summary,
        blocking=True,
        requested_action=concerns_action,
        supporting_artifacts=[state.artifacts[item] for item in gate_artifact_ids],
        options=[
            ReviewOptionV1(option_id=kind.value, label=_OPTION_TEXT[kind][0], consequence=_OPTION_TEXT[kind][1])
            for kind in gate_policy.allowed_decisions
        ],
        requested_at=requested_at,
        requested_by=CONTROLLER_IDENTITY,
        provenance=ProvenanceLinkV1(
            run_id=state.run_id, input_artifact_ids=list(gate_artifact_ids), recorded_at=requested_at
        ),
    )
    return PendingReviewV1(
        request=request,
        gate=gate,
        requested_via=via,
        allowed_decisions=list(gate_policy.allowed_decisions),
        pre_review_stage=state.stage,
        concerns_action=concerns_action,
        gate_artifact_ids=list(gate_artifact_ids),
    )


def validate_decision(
    *,
    state: SupervisorStateV1,
    paused_state_sha256: str,
    decision: HumanReviewDecisionV1,
    policy: SupervisorPolicyV1,
) -> None:
    """Raise ReviewDecisionError unless the decision exactly answers the paused review."""
    pending = state.pending_review
    if state.stage != WorkflowStage.AWAITING_HUMAN_REVIEW or pending is None:
        raise ReviewDecisionError("the run is not paused for human review")
    if decision.run_id != state.run_id:
        raise ReviewDecisionError("decision run_id does not match the paused run")
    if decision.review_id != pending.request.review_id:
        raise ReviewDecisionError("decision does not reference the pending review request")
    if decision.paused_state_sha256 != paused_state_sha256:
        raise ReviewDecisionError("decision is bound to a different (stale or altered) paused state")
    if decision.decision not in pending.allowed_decisions:
        raise ReviewDecisionError(
            f"{decision.decision} is not an allowed option for {pending.gate}: "
            f"{[item.value for item in pending.allowed_decisions]}"
        )
    acting_identities = {action.requested_by.casefold() for action in state.actions}
    acting_identities.add(CONTROLLER_IDENTITY)
    if decision.reviewer_id.casefold() in acting_identities:
        raise ReviewDecisionError("the reviewer identity is an acting Supervisor/model identity")
    if any(item.decision_id == decision.decision_id for item in state.review_decisions):
        raise ReviewDecisionError("decision_id has already been applied")
    if decision.decision == ReviewDecisionKind.PROVIDE_NEW_INPUT:
        expected_role = policy.review_gate(pending.gate).new_input_role
        if len(decision.new_inputs) != 1 or decision.new_inputs[0].role != expected_role:
            raise ReviewDecisionError(f"PROVIDE_NEW_INPUT requires exactly one input with role {expected_role!r}")
        if decision.new_inputs[0].artifact_id in state.artifacts:
            raise ReviewDecisionError("a new input must have a new artifact ID")


def new_input_refs(decision: HumanReviewDecisionV1) -> list[ArtifactRefV1]:
    return list(decision.new_inputs)
