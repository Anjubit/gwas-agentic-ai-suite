"""Contracts for the bounded Phase 3 Supervisor control plane.

The Supervisor's AI component only proposes workflow actions. Scientific results are produced and
validated by deterministic tools; these contracts record proposals, deterministic guardrail verdicts,
workflow state, human review, and hash-chained decision provenance. None of them carries a scientific
value that a model could set.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import ConfigDict, Field, model_validator

from .agent import AgentActionV1, AgentObservationV1, HumanReviewReason, HumanReviewRequestV1
from .base import ArtifactRefV1, ContractModel, ToolIdentityV1
from .enums import AgentActionName

ARTIFACT_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]*$"
SHA256_PATTERN = r"^[0-9a-f]{64}$"

# Actions that Phase 3 must never expose, whatever a policy file says.
PHASE3_PROHIBITED_ACTIONS = frozenset(
    {
        AgentActionName.DISCOVER_STUDIES,
        AgentActionName.SELECT_STUDY,
        AgentActionName.ACQUIRE_INPUT,
        AgentActionName.INSPECT_INPUT,
        AgentActionName.SYNTHESISE_EVIDENCE,
        AgentActionName.VALIDATE_EVIDENCE,
    }
)

# Reviewer identities that can never approve: the Supervisor, models, providers, and agents.
RESERVED_REVIEWER_PREFIXES = ("supervisor", "model", "provider", "llm", "agent", "system")


class WorkflowStage(StrEnum):
    INITIALISED = "INITIALISED"
    BUILD_RESOLVED = "BUILD_RESOLVED"
    HARMONISED = "HARMONISED"
    HARMONISATION_VALIDATED = "HARMONISATION_VALIDATED"
    POST_GWAS_COMPLETE = "POST_GWAS_COMPLETE"
    EVIDENCE_RETRIEVED = "EVIDENCE_RETRIEVED"
    REPORT_GENERATED = "REPORT_GENERATED"
    AWAITING_HUMAN_REVIEW = "AWAITING_HUMAN_REVIEW"
    COMPLETED = "COMPLETED"
    STOPPED_BY_POLICY = "STOPPED_BY_POLICY"
    STOPPED_BY_REVIEWER = "STOPPED_BY_REVIEWER"
    STOPPED_BY_AGENT = "STOPPED_BY_AGENT"
    FAILED = "FAILED"


TERMINAL_STAGES = frozenset(
    {
        WorkflowStage.COMPLETED,
        WorkflowStage.STOPPED_BY_POLICY,
        WorkflowStage.STOPPED_BY_REVIEWER,
        WorkflowStage.STOPPED_BY_AGENT,
        WorkflowStage.FAILED,
    }
)


class TerminalReason(StrEnum):
    WORKFLOW_COMPLETE = "WORKFLOW_COMPLETE"
    AGENT_STOP = "AGENT_STOP"
    SCIENTIFIC_GATE_STOP = "SCIENTIFIC_GATE_STOP"
    INTEGRITY_FAILURE = "INTEGRITY_FAILURE"
    STEP_BUDGET_EXHAUSTED = "STEP_BUDGET_EXHAUSTED"
    AGENT_NON_CONVERGENT = "AGENT_NON_CONVERGENT"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
    TOOL_FAILURE = "TOOL_FAILURE"
    REVIEWER_STOP = "REVIEWER_STOP"
    CLOUD_NOT_APPROVED = "CLOUD_NOT_APPROVED"


TERMINAL_STAGE_BY_REASON = {
    TerminalReason.WORKFLOW_COMPLETE: WorkflowStage.COMPLETED,
    TerminalReason.AGENT_STOP: WorkflowStage.STOPPED_BY_AGENT,
    TerminalReason.REVIEWER_STOP: WorkflowStage.STOPPED_BY_REVIEWER,
    TerminalReason.TOOL_FAILURE: WorkflowStage.FAILED,
    TerminalReason.SCIENTIFIC_GATE_STOP: WorkflowStage.STOPPED_BY_POLICY,
    TerminalReason.INTEGRITY_FAILURE: WorkflowStage.STOPPED_BY_POLICY,
    TerminalReason.STEP_BUDGET_EXHAUSTED: WorkflowStage.STOPPED_BY_POLICY,
    TerminalReason.AGENT_NON_CONVERGENT: WorkflowStage.STOPPED_BY_POLICY,
    TerminalReason.MODEL_UNAVAILABLE: WorkflowStage.STOPPED_BY_POLICY,
    TerminalReason.CLOUD_NOT_APPROVED: WorkflowStage.STOPPED_BY_POLICY,
}


class SupervisorVerdict(StrEnum):
    ALLOW = "ALLOW"
    BLOCK = "BLOCK"
    HUMAN_REVIEW = "HUMAN_REVIEW"
    STOP = "STOP"


class StageGateStatus(StrEnum):
    PASSED = "PASSED"
    HUMAN_REVIEW = "HUMAN_REVIEW"
    STOP = "STOP"


class ReviewGate(StrEnum):
    """Why a human review is open; keys the versioned review policy table."""

    BUILD_GATE = "BUILD_GATE"
    HARMONISATION_ESCALATION = "HARMONISATION_ESCALATION"
    HARMONISATION_DROP_GATE = "HARMONISATION_DROP_GATE"
    HARMONISATION_REFERENCE_MISMATCH_GATE = "HARMONISATION_REFERENCE_MISMATCH_GATE"
    REPEATED_TOOL_FAILURE = "REPEATED_TOOL_FAILURE"
    MODEL_OUTPUT_FAILURE = "MODEL_OUTPUT_FAILURE"
    REPEATED_ACTION = "REPEATED_ACTION"
    AGENT_REQUESTED = "AGENT_REQUESTED"


# Scientific uncertainty that needs new scientific information; approval can never waive it.
NON_WAIVABLE_REVIEW_GATES = frozenset(
    {
        ReviewGate.BUILD_GATE,
        ReviewGate.HARMONISATION_ESCALATION,
        ReviewGate.HARMONISATION_REFERENCE_MISMATCH_GATE,
    }
)


class ReviewDecisionKind(StrEnum):
    APPROVE_CONTINUE = "APPROVE_CONTINUE"
    PROVIDE_NEW_INPUT = "PROVIDE_NEW_INPUT"
    STOP = "STOP"


class ReviewRequestedVia(StrEnum):
    PROVIDER_PROPOSAL = "PROVIDER_PROPOSAL"
    SCIENTIFIC_GATE = "SCIENTIFIC_GATE"
    GUARDRAIL = "GUARDRAIL"
    PROVIDER_FAILURE = "PROVIDER_FAILURE"


class DecisionKind(StrEnum):
    PROVIDER_PROPOSAL = "PROVIDER_PROPOSAL"
    FORCED_SINGLE_ACTION = "FORCED_SINGLE_ACTION"
    POLICY_PRE_STOP = "POLICY_PRE_STOP"
    PROVIDER_FAILURE_FALLBACK = "PROVIDER_FAILURE_FALLBACK"
    HUMAN_REVIEW_RESUME = "HUMAN_REVIEW_RESUME"


class ProviderErrorKind(StrEnum):
    NONE = "NONE"
    UNAVAILABLE = "UNAVAILABLE"
    TIMEOUT = "TIMEOUT"
    EMPTY = "EMPTY"
    MALFORMED_JSON = "MALFORMED_JSON"
    SCHEMA_INVALID = "SCHEMA_INVALID"
    REPLAY_DIVERGENCE = "REPLAY_DIVERGENCE"


class EndpointClassification(StrEnum):
    IN_PROCESS = "IN_PROCESS"
    LOCAL = "LOCAL"
    CLOUD = "CLOUD"


class ExecutionMode(StrEnum):
    """Operator-declared nature of a tool: never inferred from tool names or outputs."""

    REAL = "REAL"
    FIXTURE = "FIXTURE"
    MOCK = "MOCK"


class ToolExecutionModesV1(ContractModel):
    """Declared execution mode of every registered scientific tool interface (no defaults)."""

    schema_version: str = "tool_execution_modes.v1"
    build_resolver: ExecutionMode
    harmonisation: ExecutionMode
    postgwas: ExecutionMode
    evidence: ExecutionMode

    def overall(self) -> ExecutionMode:
        modes = {self.build_resolver, self.harmonisation, self.postgwas, self.evidence}
        if modes == {ExecutionMode.REAL}:
            return ExecutionMode.REAL
        return ExecutionMode.MOCK if ExecutionMode.MOCK in modes else ExecutionMode.FIXTURE


class SupervisorProposalV1(ContractModel):
    """The only structure a provider may return. It has no parameter, path, URL, or approval field."""

    schema_version: str = "supervisor_proposal.v1"
    action: AgentActionName
    input_artifact_ids: list[str] = Field(default_factory=list, max_length=16)
    reason: str = Field(min_length=1, max_length=500)
    review_reason: HumanReviewReason | None = None

    @model_validator(mode="after")
    def bounded_references(self) -> "SupervisorProposalV1":
        import re

        pattern = re.compile(ARTIFACT_ID_PATTERN)
        if any(not pattern.fullmatch(value) for value in self.input_artifact_ids):
            raise ValueError("artifact references must be registered artifact IDs, not paths or URLs")
        if len(set(self.input_artifact_ids)) != len(self.input_artifact_ids):
            raise ValueError("artifact references must be unique")
        if self.review_reason is not None and self.action != AgentActionName.REQUEST_HUMAN_REVIEW:
            raise ValueError("review_reason is valid only with REQUEST_HUMAN_REVIEW")
        return self


class PipelineStepV1(ContractModel):
    from_stage: WorkflowStage
    action: AgentActionName
    success_stage: WorkflowStage
    required_input_roles: list[str] = Field(default_factory=list)
    optional_input_roles: list[str] = Field(default_factory=list)


class ReviewGatePolicyV1(ContractModel):
    gate: ReviewGate
    reason: HumanReviewReason
    allowed_decisions: list[ReviewDecisionKind] = Field(min_length=1)
    approve_continue_stage: WorkflowStage | None = None
    new_input_role: str | None = None
    new_input_reentry_stage: WorkflowStage | None = None

    @model_validator(mode="after")
    def scientific_uncertainty_is_not_waivable(self) -> "ReviewGatePolicyV1":
        if ReviewDecisionKind.STOP not in self.allowed_decisions:
            raise ValueError("every review gate must allow STOP")
        if ReviewDecisionKind.APPROVE_CONTINUE in self.allowed_decisions:
            if self.gate in NON_WAIVABLE_REVIEW_GATES:
                raise ValueError(f"{self.gate} needs new scientific input and cannot be approved away")
        elif self.approve_continue_stage is not None:
            raise ValueError("approve_continue_stage requires APPROVE_CONTINUE")
        if ReviewDecisionKind.PROVIDE_NEW_INPUT in self.allowed_decisions:
            if not self.new_input_role or self.new_input_reentry_stage is None:
                raise ValueError("PROVIDE_NEW_INPUT requires an input role and a re-entry stage")
        elif self.new_input_role or self.new_input_reentry_stage:
            raise ValueError("new-input fields require PROVIDE_NEW_INPUT")
        return self


class EvidenceTargetPolicyV1(ContractModel):
    """Deterministic, versioned top-N selection by the post-GWAS tool's own rank (1 = highest priority)."""

    schema_version: str = "evidence_target_policy.v1"
    policy_id: str = Field(min_length=1)
    policy_version: str = Field(min_length=1)
    top_n: int = Field(ge=1, le=50)
    symbol_field: str = Field(min_length=1)
    rank_field: str = Field(min_length=1)
    query_template: str = Field(min_length=1)
    max_results_per_source: int = Field(ge=1, le=100)
    # Optional preference (policy >= 1.2.0): select only ranked genes of this gene-reference biotype, in rank
    # order; when none is ranked, or no biotype source exists, fall back to rank order and record why.
    preferred_biotype: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def template_is_bounded(self) -> "EvidenceTargetPolicyV1":
        import string

        fields = {name for _, name, _, _ in string.Formatter().parse(self.query_template) if name}
        if "gene" not in fields or not fields <= {"gene", "phenotype"}:
            raise ValueError("query_template may use only {gene} (required) and {phenotype}")
        return self


class SupervisorPolicyV1(ContractModel):
    """Versioned deterministic policy. No field is readable or writable by a provider."""

    schema_version: str = "supervisor_policy.v1"
    policy_id: str = Field(min_length=1)
    policy_version: str = Field(min_length=1)
    allowed_actions: list[AgentActionName] = Field(min_length=2)
    pipeline: list[PipelineStepV1] = Field(min_length=1)
    max_steps: int = Field(ge=1, le=200)
    max_llm_retries: int = Field(ge=0, le=10)
    max_tool_retries: int = Field(ge=0, le=10)
    max_identical_actions: int = Field(ge=1, le=20)
    max_consecutive_blocks: int = Field(ge=1, le=20)
    review_gates: list[ReviewGatePolicyV1] = Field(min_length=1)
    evidence_targets: EvidenceTargetPolicyV1
    prompt_template_id: str = Field(min_length=1)
    prompt_template_version: str = Field(min_length=1)
    provider_parameters: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    provider_timeout_seconds: float = Field(gt=0, le=600)
    allow_cloud: bool = False
    cloud_approval_reference: str | None = None

    @model_validator(mode="after")
    def policy_is_bounded_and_consistent(self) -> "SupervisorPolicyV1":
        allowed = set(self.allowed_actions)
        if allowed & PHASE3_PROHIBITED_ACTIONS:
            raise ValueError(f"Phase 3 prohibits actions: {sorted(allowed & PHASE3_PROHIBITED_ACTIONS)}")
        if not {AgentActionName.STOP, AgentActionName.REQUEST_HUMAN_REVIEW} <= allowed:
            raise ValueError("STOP and REQUEST_HUMAN_REVIEW must always be allowed")
        stages = [step.from_stage for step in self.pipeline]
        if len(stages) != len(set(stages)):
            raise ValueError("each stage may have exactly one pipeline action")
        for step in self.pipeline:
            if step.action not in allowed:
                raise ValueError(f"pipeline action {step.action} is not allowlisted")
            if step.from_stage in TERMINAL_STAGES or step.success_stage in TERMINAL_STAGES:
                raise ValueError("pipeline steps cannot start or end at terminal stages")
        if self.max_identical_actions <= self.max_tool_retries:
            raise ValueError("max_identical_actions must exceed max_tool_retries")
        gates = [item.gate for item in self.review_gates]
        if set(gates) != set(ReviewGate) or len(gates) != len(set(gates)):
            raise ValueError("review_gates must define every ReviewGate exactly once")
        if self.allow_cloud and not self.cloud_approval_reference:
            raise ValueError("cloud providers require a recorded approval reference")
        return self

    def step_for_stage(self, stage: WorkflowStage) -> PipelineStepV1 | None:
        return next((step for step in self.pipeline if step.from_stage == stage), None)

    def step_for_action(self, action: AgentActionName) -> PipelineStepV1 | None:
        return next((step for step in self.pipeline if step.action == action), None)

    def review_gate(self, gate: ReviewGate) -> ReviewGatePolicyV1:
        return next(item for item in self.review_gates if item.gate == gate)


class StageResultV1(ContractModel):
    """Deterministic gate outcome of one executed scientific action."""

    schema_version: str = "stage_result.v1"
    action: AgentActionName
    observation_id: str = Field(min_length=1)
    gate: StageGateStatus
    gate_key: ReviewGate | None = None
    rule_id: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    artifact_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def review_gate_named(self) -> "StageResultV1":
        if self.gate == StageGateStatus.HUMAN_REVIEW and self.gate_key is None:
            raise ValueError("HUMAN_REVIEW stage results must name their review gate")
        return self


class SupervisorGuardrailDecisionV1(ContractModel):
    schema_version: str = "supervisor_guardrail_decision.v1"
    verdict: SupervisorVerdict
    rule_id: str = Field(min_length=1)
    policy_version: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    action_id: str | None = None
    review_gate: ReviewGate | None = None
    terminal_reason: TerminalReason | None = None


class PendingReviewV1(ContractModel):
    schema_version: str = "pending_review.v1"
    request: HumanReviewRequestV1
    gate: ReviewGate
    requested_via: ReviewRequestedVia
    allowed_decisions: list[ReviewDecisionKind] = Field(min_length=1)
    pre_review_stage: WorkflowStage
    concerns_action: AgentActionName | None = None
    gate_artifact_ids: list[str] = Field(default_factory=list)


class HumanReviewDecisionV1(ContractModel):
    """An externally supplied review decision; it enters only through Supervisor.resume()."""

    schema_version: str = "human_review_decision.v1"
    decision_id: str = Field(min_length=1, pattern=ARTIFACT_ID_PATTERN)
    review_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    decision: ReviewDecisionKind
    reviewer_id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9][A-Za-z0-9._@:-]*$")
    decided_at: datetime
    rationale: str = Field(min_length=1)
    paused_state_sha256: str = Field(pattern=SHA256_PATTERN)
    new_inputs: list[ArtifactRefV1] = Field(default_factory=list)

    @model_validator(mode="after")
    def reviewer_is_human_and_inputs_match(self) -> "HumanReviewDecisionV1":
        reviewer = self.reviewer_id.casefold()
        if any(reviewer == prefix or reviewer.startswith(prefix + ":") for prefix in RESERVED_REVIEWER_PREFIXES):
            raise ValueError("reviewer identity belongs to a supervisor/model/provider namespace")
        if (self.decision == ReviewDecisionKind.PROVIDE_NEW_INPUT) != bool(self.new_inputs):
            raise ValueError("new_inputs are required for, and only for, PROVIDE_NEW_INPUT")
        return self


class ApprovalGrantV1(ContractModel):
    """A human approval scoped to one review gate on exact artifacts."""

    schema_version: str = "approval_grant.v1"
    gate: ReviewGate
    review_id: str = Field(min_length=1)
    decision_id: str = Field(min_length=1)
    reviewer_id: str = Field(min_length=1)
    artifact_ids: list[str] = Field(default_factory=list)


class SupervisorCountersV1(ContractModel):
    schema_version: str = "supervisor_counters.v1"
    provider_calls: int = Field(default=0, ge=0)
    invalid_provider_outputs: int = Field(default=0, ge=0)
    forced_steps: int = Field(default=0, ge=0)
    consecutive_blocks: int = Field(default=0, ge=0)
    identical_action_streak: int = Field(default=0, ge=0)
    last_action_signature: str | None = None
    tool_failures: dict[str, int] = Field(default_factory=dict)


class SupervisorStateV1(ContractModel):
    """Structured, serialisable Supervisor memory. Changed only by supervisor.state transitions."""

    model_config = ConfigDict(**{**ContractModel.model_config, "frozen": True})

    schema_version: str = "supervisor_state.v1"
    run_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
    policy_id: str = Field(min_length=1)
    policy_version: str = Field(min_length=1)
    policy_sha256: str = Field(pattern=SHA256_PATTERN)
    inputs_sha256: str = Field(pattern=SHA256_PATTERN)
    execution_modes: ToolExecutionModesV1
    stage: WorkflowStage = WorkflowStage.INITIALISED
    step: int = Field(default=0, ge=0)
    artifacts: dict[str, ArtifactRefV1] = Field(default_factory=dict)
    current_roles: dict[str, str] = Field(default_factory=dict)
    stage_results: list[StageResultV1] = Field(default_factory=list)
    open_gate: StageResultV1 | None = None
    actions: list[AgentActionV1] = Field(default_factory=list)
    observations: list[AgentObservationV1] = Field(default_factory=list)
    guardrail_decisions: list[SupervisorGuardrailDecisionV1] = Field(default_factory=list)
    pending_review: PendingReviewV1 | None = None
    review_requests: list[HumanReviewRequestV1] = Field(default_factory=list)
    review_decisions: list[HumanReviewDecisionV1] = Field(default_factory=list)
    approvals: list[ApprovalGrantV1] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    failures: list[str] = Field(default_factory=list)
    counters: SupervisorCountersV1 = Field(default_factory=SupervisorCountersV1)
    terminal_reason: TerminalReason | None = None

    @model_validator(mode="after")
    def state_invariants(self) -> "SupervisorStateV1":
        if any(key != value.artifact_id for key, value in self.artifacts.items()):
            raise ValueError("artifact registry keys must equal artifact IDs")
        if any(value not in self.artifacts for value in self.current_roles.values()):
            raise ValueError("current roles must reference registered artifacts")
        if (self.stage in TERMINAL_STAGES) != (self.terminal_reason is not None):
            raise ValueError("terminal stages require, and only they allow, a terminal reason")
        if self.terminal_reason is not None and TERMINAL_STAGE_BY_REASON[self.terminal_reason] != self.stage:
            raise ValueError("terminal reason does not match terminal stage")
        if (self.stage == WorkflowStage.AWAITING_HUMAN_REVIEW) != (self.pending_review is not None):
            raise ValueError("AWAITING_HUMAN_REVIEW requires, and only it allows, a pending review")
        if self.open_gate is not None and self.open_gate.gate == StageGateStatus.PASSED:
            raise ValueError("an open gate cannot be PASSED")
        return self


class ProviderAttemptV1(ContractModel):
    """One provider attempt; raw_response is stored exactly as received (no whitespace stripping)."""

    model_config = ConfigDict(**{**ContractModel.model_config, "str_strip_whitespace": False})

    schema_version: str = "provider_attempt.v1"
    attempt: int = Field(ge=0)
    prompt_sha256: str = Field(pattern=SHA256_PATTERN)
    raw_response: str | None = None
    error: ProviderErrorKind
    error_message: str | None = None
    parse_error: str | None = None
    latency_ms: float = Field(ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    provider_metadata: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class ProviderCallRecordV1(ContractModel):
    schema_version: str = "provider_call_record.v1"
    provider: str = Field(min_length=1)
    model: str | None = None
    endpoint: EndpointClassification
    parameters: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    prompt_template_id: str = Field(min_length=1)
    prompt_template_version: str = Field(min_length=1)
    prompt_template_sha256: str = Field(pattern=SHA256_PATTERN)
    context_sha256: str = Field(pattern=SHA256_PATTERN)
    json_schema_sha256: str = Field(pattern=SHA256_PATTERN)
    attempts: list[ProviderAttemptV1] = Field(min_length=1)


class SupervisorDecisionRecordV1(ContractModel):
    """One append-only, hash-chained provenance record per Supervisor step or review resume."""

    schema_version: str = "supervisor_decision_record.v1"
    run_id: str = Field(min_length=1)
    sequence: int = Field(ge=1)
    step: int = Field(ge=0)
    recorded_at: datetime
    decision_kind: DecisionKind
    state_before_sha256: str = Field(pattern=SHA256_PATTERN)
    stage_before: WorkflowStage
    available_actions: list[AgentActionName] = Field(default_factory=list)
    provider_call: ProviderCallRecordV1 | None = None
    proposal: SupervisorProposalV1 | None = None
    action: AgentActionV1 | None = None
    guardrail: SupervisorGuardrailDecisionV1 | None = None
    dispatched_tool: str | None = None
    tool_identity: ToolIdentityV1 | None = None
    observation: AgentObservationV1 | None = None
    output_artifacts: list[ArtifactRefV1] = Field(default_factory=list)
    review_request: HumanReviewRequestV1 | None = None
    review_decision: HumanReviewDecisionV1 | None = None
    state_after_sha256: str = Field(pattern=SHA256_PATTERN)
    stage_after: WorkflowStage
    terminal_reason: TerminalReason | None = None
    counters: SupervisorCountersV1
    previous_record_sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def chain_starts_once(self) -> "SupervisorDecisionRecordV1":
        if (self.sequence == 1) != (self.previous_record_sha256 is None):
            raise ValueError("only the first record may omit previous_record_sha256")
        return self


class SupervisorReportV1(ContractModel):
    """Deterministic report assembled only from verified contracts, state and the decision log.

    JSON, Markdown and HTML renderings are presentations of this one object; renderers compute no
    scientific values and never include model-written text.
    """

    schema_version: str = "supervisor_report.v1"
    run_id: str = Field(min_length=1)
    generated_at: datetime
    report_kind: str = Field(pattern=r"^(GENERATE_REPORT|FINAL)$")
    stage: WorkflowStage
    step: int = Field(ge=0)
    termination_reason: TerminalReason | None = None
    execution_mode: ExecutionMode
    tool_execution_modes: ToolExecutionModesV1
    provider: dict[str, Any] = Field(default_factory=dict)
    workflow: list[dict[str, Any]] = Field(default_factory=list)
    input: dict[str, Any] = Field(default_factory=dict)
    build: dict[str, Any] = Field(default_factory=dict)
    harmonisation: dict[str, Any] = Field(default_factory=dict)
    postgwas: dict[str, Any] = Field(default_factory=dict)
    literature_retrieval: dict[str, Any] = Field(default_factory=dict)
    decisions: list[dict[str, Any]] = Field(default_factory=list)
    human_review: dict[str, Any] = Field(default_factory=dict)
    actions: list[dict[str, Any]] = Field(default_factory=list)
    observations: list[dict[str, Any]] = Field(default_factory=list)
    gate_results: list[StageResultV1] = Field(default_factory=list)
    artifacts: list[ArtifactRefV1] = Field(default_factory=list)
    artifact_verification: dict[str, Any] = Field(default_factory=dict)
    provenance: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def mode_matches_tools(self) -> "SupervisorReportV1":
        if self.execution_mode != self.tool_execution_modes.overall():
            raise ValueError("report execution mode must be derived from the declared tool modes")
        return self
