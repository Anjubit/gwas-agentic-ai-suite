"""Deterministic Supervisor guardrails (G1–G14). A provider cannot override any verdict.

Rules are evaluated in order and the first non-ALLOW verdict wins:

G1  action allowlist                          BLOCK
G2  legal from the current state              BLOCK
G3  no model/action-supplied parameters       BLOCK
G4  artifact references exist and are current BLOCK
G5  referenced artifacts re-hash correctly    STOP (integrity)
G6  prerequisite stage passed (or approved)   BLOCK, or HUMAN_REVIEW for an unapproved review gate
G7  open scientific gate restricts actions    BLOCK
G10 tool retry limit                          HUMAN_REVIEW
G9  repeated identical action limit           HUMAN_REVIEW
G11 maximum steps (pre-decision)              STOP
G14 cloud provider without approval (pre)     STOP
G12 consecutive blocks and G13 termination semantics are applied by the Supervisor loop.
"""

from __future__ import annotations

from collections.abc import Callable

from gwas_agentic_ai.contracts.agent import AgentActionV1
from gwas_agentic_ai.contracts.base import ArtifactRefV1
from gwas_agentic_ai.contracts.enums import AgentActionName
from gwas_agentic_ai.contracts.supervisor import (
    EndpointClassification,
    ReviewGate,
    StageGateStatus,
    SupervisorGuardrailDecisionV1,
    SupervisorPolicyV1,
    SupervisorStateV1,
    SupervisorVerdict,
    TerminalReason,
)
from gwas_agentic_ai.supervisor.errors import SupervisorIntegrityError
from gwas_agentic_ai.supervisor.router import action_signature, available_actions, required_input_ids

ArtifactVerifier = Callable[[ArtifactRefV1], object]


def _decision(
    policy: SupervisorPolicyV1,
    verdict: SupervisorVerdict,
    rule_id: str,
    reason: str,
    *,
    action: AgentActionV1 | None = None,
    review_gate: ReviewGate | None = None,
    terminal_reason: TerminalReason | None = None,
) -> SupervisorGuardrailDecisionV1:
    return SupervisorGuardrailDecisionV1(
        verdict=verdict,
        rule_id=rule_id,
        policy_version=f"{policy.policy_id}@{policy.policy_version}",
        reason=reason,
        action_id=action.action_id if action else None,
        review_gate=review_gate,
        terminal_reason=terminal_reason,
    )


def pre_decision(
    state: SupervisorStateV1, policy: SupervisorPolicyV1, endpoint: EndpointClassification
) -> SupervisorGuardrailDecisionV1 | None:
    """Checks applied before any provider call: G11 step budget and G14 cloud approval."""
    if state.step >= policy.max_steps:
        return _decision(
            policy, SupervisorVerdict.STOP, "G11_MAX_STEPS",
            f"step budget exhausted ({state.step}/{policy.max_steps})",
            terminal_reason=TerminalReason.STEP_BUDGET_EXHAUSTED,
        )
    if endpoint == EndpointClassification.CLOUD and not (policy.allow_cloud and policy.cloud_approval_reference):
        return _decision(
            policy, SupervisorVerdict.STOP, "G14_CLOUD_NOT_APPROVED",
            "cloud provider configured without an explicit approved cloud policy; nothing was sent",
            terminal_reason=TerminalReason.CLOUD_NOT_APPROVED,
        )
    return None


def _approved(state: SupervisorStateV1, gate: ReviewGate, artifact_ids: list[str]) -> bool:
    return any(
        grant.gate == gate and sorted(grant.artifact_ids) == sorted(artifact_ids) for grant in state.approvals
    )


def evaluate(
    state: SupervisorStateV1,
    action: AgentActionV1,
    policy: SupervisorPolicyV1,
    *,
    verify: ArtifactVerifier,
) -> SupervisorGuardrailDecisionV1:
    """Return the deterministic verdict for one proposed action."""

    def verdict(kind: SupervisorVerdict, rule: str, reason: str, **extra) -> SupervisorGuardrailDecisionV1:
        return _decision(policy, kind, rule, reason, action=action, **extra)

    if action.action not in policy.allowed_actions:
        return verdict(SupervisorVerdict.BLOCK, "G1_ACTION_ALLOWLIST", f"{action.action} is not allowlisted")
    legal = available_actions(state, policy)
    if action.action not in legal:
        return verdict(
            SupervisorVerdict.BLOCK, "G2_LEGAL_TRANSITION",
            f"{action.action} is not legal from {state.stage}; legal: {[item.value for item in legal]}",
        )
    if action.parameters:
        return verdict(
            SupervisorVerdict.BLOCK, "G3_NO_SUPPLIED_PARAMETERS",
            f"actions may not carry parameters; scientific parameters come only from versioned inputs: "
            f"{sorted(action.parameters)}",
        )
    unknown = [item for item in action.input_artifact_ids if item not in state.artifacts]
    if unknown:
        return verdict(SupervisorVerdict.BLOCK, "G4_ARTIFACT_REFERENCE", f"unregistered artifact references: {unknown}")
    required = required_input_ids(state, policy, action.action) or []
    if sorted(action.input_artifact_ids) != sorted(required):
        return verdict(
            SupervisorVerdict.BLOCK, "G4_ARTIFACT_REFERENCE",
            f"{action.action} must reference exactly the current artifacts {sorted(required)}",
        )
    for artifact_id in action.input_artifact_ids:
        try:
            verify(state.artifacts[artifact_id])
        except SupervisorIntegrityError as exc:
            return verdict(
                SupervisorVerdict.STOP, "G5_ARTIFACT_INTEGRITY", str(exc),
                terminal_reason=TerminalReason.INTEGRITY_FAILURE,
            )

    step = policy.step_for_action(action.action)
    if step is not None:
        previous = next((item for item in policy.pipeline if item.success_stage == step.from_stage), None)
        if previous is not None:
            result = next((item for item in reversed(state.stage_results) if item.action == previous.action), None)
            if result is None:
                return verdict(
                    SupervisorVerdict.BLOCK, "G6_PREREQUISITE_STAGE", f"{previous.action} has not completed"
                )
            if result.gate == StageGateStatus.STOP:
                return verdict(
                    SupervisorVerdict.BLOCK, "G6_PREREQUISITE_STAGE", f"{previous.action} ended in a STOP gate"
                )
            if result.gate == StageGateStatus.HUMAN_REVIEW and not _approved(
                state, result.gate_key, result.artifact_ids
            ):
                return verdict(
                    SupervisorVerdict.HUMAN_REVIEW, "G8_APPROVAL_REQUIRED",
                    f"{previous.action} requires an external human approval before {action.action}",
                    review_gate=result.gate_key,
                )
    if state.open_gate is not None and action.action not in {
        AgentActionName.REQUEST_HUMAN_REVIEW, AgentActionName.STOP
    }:
        return verdict(SupervisorVerdict.BLOCK, "G7_SCIENTIFIC_GATE", "an open scientific gate restricts actions")

    if step is not None and state.counters.tool_failures.get(action.action.value, 0) > policy.max_tool_retries:
        return verdict(
            SupervisorVerdict.HUMAN_REVIEW, "G10_TOOL_RETRY_LIMIT",
            f"{action.action} failed more than {policy.max_tool_retries} retries",
            review_gate=ReviewGate.REPEATED_TOOL_FAILURE,
        )
    streak = (
        state.counters.identical_action_streak
        if state.counters.last_action_signature == action_signature(action)
        else 0
    )
    if action.action != AgentActionName.STOP and streak >= policy.max_identical_actions:
        return verdict(
            SupervisorVerdict.HUMAN_REVIEW, "G9_REPEATED_ACTION",
            f"{action.action} proposed {streak + 1} consecutive times",
            review_gate=ReviewGate.REPEATED_ACTION,
        )
    return verdict(SupervisorVerdict.ALLOW, "ALLOW", "all deterministic guardrails passed")
