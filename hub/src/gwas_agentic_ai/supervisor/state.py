"""The single, pure transition mechanism for SupervisorStateV1.

Tools and providers never receive the state object; they cannot mutate it. Every state change is a
new validated SupervisorStateV1 returned by one of the functions below, and its SHA256 is recorded.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from gwas_agentic_ai.contracts.agent import AgentActionV1, AgentObservationV1, ObservationStatus
from gwas_agentic_ai.contracts.base import ArtifactRefV1
from gwas_agentic_ai.contracts.supervisor import (
    TERMINAL_STAGE_BY_REASON,
    TERMINAL_STAGES,
    ApprovalGrantV1,
    DecisionKind,
    HumanReviewDecisionV1,
    PendingReviewV1,
    ReviewDecisionKind,
    ReviewGate,
    StageGateStatus,
    StageResultV1,
    SupervisorGuardrailDecisionV1,
    SupervisorPolicyV1,
    SupervisorStateV1,
    SupervisorVerdict,
    TerminalReason,
    ToolExecutionModesV1,
    WorkflowStage,
)

from .errors import SupervisorIntegrityError, SupervisorStateError
from .hashing import canonical_sha256
from .router import action_signature


@dataclass(frozen=True)
class StepOutcome:
    """Everything one Supervisor step produced, before it is folded into a new state."""

    decision_kind: DecisionKind
    action: AgentActionV1 | None = None
    guardrail: SupervisorGuardrailDecisionV1 | None = None
    observation: AgentObservationV1 | None = None
    produced: tuple[tuple[str, ArtifactRefV1], ...] = ()
    stage_result: StageResultV1 | None = None
    pending_review: PendingReviewV1 | None = None
    terminal_reason: TerminalReason | None = None
    provider_calls: int = 0
    invalid_outputs: int = 0
    warnings: tuple[str, ...] = field(default_factory=tuple)
    failures: tuple[str, ...] = field(default_factory=tuple)


def state_sha256(state: SupervisorStateV1) -> str:
    return canonical_sha256(state)


def initial_state(
    *,
    run_id: str,
    policy: SupervisorPolicyV1,
    policy_sha256: str,
    inputs_sha256: str,
    inputs: list[tuple[str, ArtifactRefV1]],
    execution_modes: ToolExecutionModesV1,
) -> SupervisorStateV1:
    artifacts = {ref.artifact_id: ref for _, ref in inputs}
    if len(artifacts) != len(inputs):
        raise SupervisorStateError("initial input artifact IDs must be unique")
    return SupervisorStateV1(
        run_id=run_id,
        policy_id=policy.policy_id,
        policy_version=policy.policy_version,
        policy_sha256=policy_sha256,
        inputs_sha256=inputs_sha256,
        execution_modes=execution_modes,
        artifacts=artifacts,
        current_roles={role: ref.artifact_id for role, ref in inputs},
    )


def _register(
    artifacts: dict[str, ArtifactRefV1], roles: dict[str, str], produced: tuple[tuple[str, ArtifactRefV1], ...]
) -> None:
    for role, ref in produced:
        existing = artifacts.get(ref.artifact_id)
        if existing is not None and existing != ref:
            raise SupervisorIntegrityError(f"artifact ID {ref.artifact_id!r} re-registered with a different identity")
        artifacts[ref.artifact_id] = ref
        roles[role] = ref.artifact_id


def apply_step(state: SupervisorStateV1, outcome: StepOutcome, policy: SupervisorPolicyV1) -> SupervisorStateV1:
    """Fold one step outcome into a new state (pure: the input state is never modified)."""
    if state.stage in TERMINAL_STAGES or state.stage == WorkflowStage.AWAITING_HUMAN_REVIEW:
        raise SupervisorStateError(f"no step may be applied in stage {state.stage}")
    if outcome.terminal_reason is not None and outcome.pending_review is not None:
        raise SupervisorStateError("a step cannot both terminate and pause")

    payload = state.model_dump(mode="python")
    artifacts = dict(state.artifacts)
    roles = dict(state.current_roles)
    _register(artifacts, roles, outcome.produced)

    counters = state.counters.model_dump(mode="python")
    counters["provider_calls"] += outcome.provider_calls
    counters["invalid_provider_outputs"] += outcome.invalid_outputs
    if outcome.decision_kind == DecisionKind.FORCED_SINGLE_ACTION:
        counters["forced_steps"] += 1
    blocked = outcome.guardrail is not None and outcome.guardrail.verdict == SupervisorVerdict.BLOCK
    counters["consecutive_blocks"] = state.counters.consecutive_blocks + 1 if blocked else 0
    tool_failures = dict(state.counters.tool_failures)
    if outcome.action is not None:
        signature = action_signature(outcome.action)
        counters["identical_action_streak"] = (
            state.counters.identical_action_streak + 1
            if signature == state.counters.last_action_signature
            else 1
        )
        counters["last_action_signature"] = signature
        if outcome.observation is not None:
            key = outcome.action.action.value
            if outcome.observation.status == ObservationStatus.FAILED:
                tool_failures[key] = tool_failures.get(key, 0) + 1
            else:
                tool_failures.pop(key, None)
    counters["tool_failures"] = tool_failures

    stage = state.stage
    open_gate = state.open_gate
    stage_results = list(state.stage_results)
    if outcome.stage_result is not None:
        stage_results.append(outcome.stage_result)
        if outcome.stage_result.gate == StageGateStatus.PASSED:
            step = policy.step_for_action(outcome.stage_result.action)
            if step is None or step.from_stage != state.stage:
                raise SupervisorStateError("a passed stage result does not match the pipeline position")
            stage = step.success_stage
            open_gate = None
        else:
            open_gate = outcome.stage_result

    pending = None
    review_requests = list(state.review_requests)
    if outcome.pending_review is not None:
        pending = outcome.pending_review
        review_requests.append(pending.request)
        stage = WorkflowStage.AWAITING_HUMAN_REVIEW
    if outcome.terminal_reason is not None:
        stage = TERMINAL_STAGE_BY_REASON[outcome.terminal_reason]

    payload.update(
        step=state.step + 1,
        stage=stage,
        artifacts=artifacts,
        current_roles=roles,
        stage_results=stage_results,
        open_gate=open_gate,
        actions=[*state.actions, *([outcome.action] if outcome.action else [])],
        observations=[*state.observations, *([outcome.observation] if outcome.observation else [])],
        guardrail_decisions=[*state.guardrail_decisions, *([outcome.guardrail] if outcome.guardrail else [])],
        pending_review=pending,
        review_requests=review_requests,
        warnings=[*state.warnings, *outcome.warnings],
        failures=[*state.failures, *outcome.failures],
        counters=counters,
        terminal_reason=outcome.terminal_reason,
    )
    return SupervisorStateV1.model_validate(payload)


def apply_review_decision(
    state: SupervisorStateV1,
    decision: HumanReviewDecisionV1,
    policy: SupervisorPolicyV1,
    *,
    verified_new_inputs: list[ArtifactRefV1],
) -> SupervisorStateV1:
    """Fold a validated external review decision into a new state (pure)."""
    pending = state.pending_review
    if pending is None or state.stage != WorkflowStage.AWAITING_HUMAN_REVIEW:
        raise SupervisorStateError("no review is pending")
    gate_policy = policy.review_gate(pending.gate)
    payload = state.model_dump(mode="python")
    counters = state.counters.model_dump(mode="python")
    counters["consecutive_blocks"] = 0
    artifacts = dict(state.artifacts)
    roles = dict(state.current_roles)
    approvals = list(state.approvals)
    open_gate = state.open_gate
    terminal: TerminalReason | None = None

    if decision.decision == ReviewDecisionKind.STOP:
        terminal = TerminalReason.REVIEWER_STOP
        stage = TERMINAL_STAGE_BY_REASON[terminal]
    elif decision.decision == ReviewDecisionKind.APPROVE_CONTINUE:
        approvals.append(
            ApprovalGrantV1(
                gate=pending.gate,
                review_id=pending.request.review_id,
                decision_id=decision.decision_id,
                reviewer_id=decision.reviewer_id,
                artifact_ids=list(pending.gate_artifact_ids),
            )
        )
        if open_gate is not None and open_gate.gate_key == pending.gate:
            open_gate = None
        if pending.gate == ReviewGate.REPEATED_TOOL_FAILURE and pending.concerns_action is not None:
            counters["tool_failures"] = {
                key: value for key, value in counters["tool_failures"].items()
                if key != pending.concerns_action.value
            }
        if pending.gate == ReviewGate.REPEATED_ACTION:
            counters["identical_action_streak"] = 0
            counters["last_action_signature"] = None
        stage = gate_policy.approve_continue_stage or pending.pre_review_stage
    else:
        if len(verified_new_inputs) != 1:
            raise SupervisorStateError("PROVIDE_NEW_INPUT registers exactly one reviewed input")
        _register(artifacts, roles, ((gate_policy.new_input_role, verified_new_inputs[0]),))
        open_gate = None
        stage = gate_policy.new_input_reentry_stage

    payload.update(
        stage=stage,
        artifacts=artifacts,
        current_roles=roles,
        open_gate=open_gate,
        pending_review=None,
        review_decisions=[*state.review_decisions, decision],
        approvals=approvals,
        counters=counters,
        terminal_reason=terminal,
    )
    return SupervisorStateV1.model_validate(payload)
