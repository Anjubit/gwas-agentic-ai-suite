"""Pure, deterministic available-actions router. The provider receives this set and nothing else."""

from __future__ import annotations

from gwas_agentic_ai.contracts.agent import AgentActionV1
from gwas_agentic_ai.contracts.enums import AgentActionName
from gwas_agentic_ai.contracts.supervisor import (
    TERMINAL_STAGES,
    StageGateStatus,
    SupervisorPolicyV1,
    SupervisorStateV1,
    WorkflowStage,
)

CONTROL_ACTIONS = (AgentActionName.REQUEST_HUMAN_REVIEW, AgentActionName.STOP)


def action_signature(action: AgentActionV1) -> str:
    """Identity of a proposed action for repeated-action accounting."""
    return action.action.value + "|" + ",".join(sorted(action.input_artifact_ids))


def required_input_ids(
    state: SupervisorStateV1, policy: SupervisorPolicyV1, action: AgentActionName
) -> list[str] | None:
    """Current artifact IDs an action must reference, or None when a required role is unavailable."""
    step = policy.step_for_action(action)
    if step is None:
        return []
    ids: list[str] = []
    for role in step.required_input_roles:
        artifact_id = state.current_roles.get(role)
        if artifact_id is None:
            return None
        ids.append(artifact_id)
    ids.extend(state.current_roles[role] for role in step.optional_input_roles if role in state.current_roles)
    return ids


def available_actions(state: SupervisorStateV1, policy: SupervisorPolicyV1) -> list[AgentActionName]:
    """Return the ordered legal action set for the current state (empty when terminal or paused)."""
    if state.stage in TERMINAL_STAGES or state.stage == WorkflowStage.AWAITING_HUMAN_REVIEW:
        return []
    if state.open_gate is not None:
        if state.open_gate.gate == StageGateStatus.STOP:
            actions = [AgentActionName.STOP]
        else:
            actions = list(CONTROL_ACTIONS)
    else:
        step = policy.step_for_stage(state.stage)
        if step is None:
            # The pipeline is exhausted (e.g. REPORT_GENERATED): the only legal transition is STOP.
            actions = [AgentActionName.STOP]
        else:
            actions = []
            if required_input_ids(state, policy, step.action) is not None:
                actions.append(step.action)
            actions.extend(CONTROL_ACTIONS)
    return [action for action in actions if action in policy.allowed_actions]


def action_inputs(state: SupervisorStateV1, policy: SupervisorPolicyV1) -> dict[str, list[str]]:
    """Artifact IDs each currently available action must reference (supplied to the provider)."""
    result: dict[str, list[str]] = {}
    for action in available_actions(state, policy):
        ids = required_input_ids(state, policy, action)
        result[action.value] = ids or []
    return result
