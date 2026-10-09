"""Deterministic build gating and human-review construction."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import Field, model_validator

from gwas_agentic_ai.contracts.agent import (
    HumanReviewReason,
    HumanReviewRequestV1,
    ReviewOptionV1,
)
from gwas_agentic_ai.contracts.base import ContractModel
from gwas_agentic_ai.contracts.build import BuildResolutionStatus, BuildResolutionV1
from gwas_agentic_ai.contracts.enums import AgentActionName, GateDecision


class BuildGateOutcome(StrEnum):
    ALLOW_NEXT_STAGE = "ALLOW_NEXT_STAGE"
    HUMAN_REVIEW_REQUIRED = "HUMAN_REVIEW_REQUIRED"
    STOP = "STOP"


class BuildGateResultV1(ContractModel):
    schema_version: str = "build_gate_result.v1"
    resolution_id: str = Field(min_length=1)
    outcome: BuildGateOutcome
    reason: str = Field(min_length=1)
    review_request: HumanReviewRequestV1 | None = None

    @model_validator(mode="after")
    def review_outcome_requires_request(self) -> "BuildGateResultV1":
        if (self.outcome == BuildGateOutcome.HUMAN_REVIEW_REQUIRED) != (
            self.review_request is not None
        ):
            raise ValueError("HUMAN_REVIEW_REQUIRED must carry exactly one review request")
        return self


def _review_reason(result: BuildResolutionV1) -> HumanReviewReason:
    return {
        BuildResolutionStatus.UNKNOWN: HumanReviewReason.UNKNOWN_BUILD,
        BuildResolutionStatus.AMBIGUOUS: HumanReviewReason.AMBIGUOUS_BUILD,
        BuildResolutionStatus.CONFLICT: HumanReviewReason.CONFLICTING_BUILD_EVIDENCE,
        BuildResolutionStatus.RESOLVED: HumanReviewReason.INSUFFICIENT_BUILD_CONFIDENCE,
    }.get(result.status, HumanReviewReason.POLICY_EXCEPTION)


def _review_reasons(result: BuildResolutionV1) -> list[str]:
    adapter = result.diagnostics.get("adapter", {}) if isinstance(result.diagnostics, dict) else {}
    reasons = adapter.get("review_reasons") if isinstance(adapter, dict) else None
    return list(reasons) if isinstance(reasons, list) and reasons else ["policy_confidence_not_authorized"]


def evaluate_build_gate(result: BuildResolutionV1) -> BuildGateResultV1:
    """Translate the immutable contract gate into an unoverrideable next-stage outcome."""
    if result.gate_decision == GateDecision.PROCEED:
        return BuildGateResultV1(
            resolution_id=result.resolution_id,
            outcome=BuildGateOutcome.ALLOW_NEXT_STAGE,
            reason="resolved supported build satisfies the explicitly supplied gate policy",
        )
    if result.gate_decision == GateDecision.STOP:
        return BuildGateResultV1(
            resolution_id=result.resolution_id,
            outcome=BuildGateOutcome.STOP,
            reason=f"build resolution status {result.status} is a terminal safety stop",
        )

    review = HumanReviewRequestV1(
        review_id=f"{result.resolution_id}:review",
        run_id=result.provenance.run_id,
        reason=_review_reason(result),
        summary=(
            f"Build result requires review: status={result.status}, "
            f"build={result.genome_build}, confidence={result.confidence}, "
            f"reasons={_review_reasons(result)}."
        ),
        requested_action=AgentActionName.RESOLVE_BUILD,
        options=[
            ReviewOptionV1(
                option_id="SUPPLY_ADDITIONAL_EVIDENCE",
                label="Supply additional evidence",
                consequence="Repeat deterministic resolution with reviewed metadata or references.",
            ),
            ReviewOptionV1(
                option_id="STOP_RUN",
                label="Stop run",
                consequence="Do not authorize downstream scientific processing.",
            ),
        ],
        requested_at=datetime.now(UTC),
        requested_by="deterministic-build-gate",
        provenance=result.provenance,
    )
    return BuildGateResultV1(
        resolution_id=result.resolution_id,
        outcome=BuildGateOutcome.HUMAN_REVIEW_REQUIRED,
        reason="build result does not satisfy the explicit proceed policy",
        review_request=review,
    )
