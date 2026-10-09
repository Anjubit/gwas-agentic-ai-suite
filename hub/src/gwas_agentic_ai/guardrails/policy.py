"""Architecture-level guardrail decisions; no scientific transformations."""

from __future__ import annotations

from pydantic import Field

from gwas_agentic_ai.contracts.base import ContractModel
from gwas_agentic_ai.contracts.build import BuildResolutionStatus, BuildResolutionV1
from gwas_agentic_ai.contracts.enums import GateDecision


class GuardrailDecisionV1(ContractModel):
    schema_version: str = "guardrail_decision.v1"
    decision: GateDecision
    rule_id: str = Field(min_length=1)
    reason: str = Field(min_length=1)


def gate_build(result: BuildResolutionV1) -> GuardrailDecisionV1:
    """Return the mandatory architecture gate encoded in the resolver contract."""
    rule_by_status = {
        BuildResolutionStatus.UNKNOWN: "BUILD_UNKNOWN_REVIEW",
        BuildResolutionStatus.AMBIGUOUS: "BUILD_AMBIGUOUS_REVIEW",
        BuildResolutionStatus.CONFLICT: "BUILD_CONFLICT_REVIEW",
        BuildResolutionStatus.UNSUPPORTED: "BUILD_UNSUPPORTED_STOP",
        BuildResolutionStatus.ERROR: "BUILD_RESOLUTION_ERROR_STOP",
        BuildResolutionStatus.RESOLVED: "BUILD_RESOLVED_GATE",
    }
    return GuardrailDecisionV1(
        decision=result.gate_decision,
        rule_id=rule_by_status[result.status],
        reason=f"resolver status={result.status}; configured decision={result.gate_decision}",
    )
