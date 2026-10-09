"""Bounded Supervisor loop.

    state -> deterministic available actions -> (provider proposal | forced single action)
          -> AgentActionV1 built by the controller -> deterministic guardrail verdict
          -> ALLOW: fixed tool dispatch | BLOCK | HUMAN_REVIEW (persisted pause) | STOP
          -> AgentObservationV1 -> pure state transition -> hash-chained decision record

The AI decision is only the proposed workflow action. Scientific results are produced and validated
by deterministic tools; the guardrail has authority over the provider.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from gwas_agentic_ai.contracts.agent import AgentActionV1, HumanReviewReason, HumanReviewRequestV1, ObservationStatus
from gwas_agentic_ai.contracts.base import ArtifactRefV1
from gwas_agentic_ai.contracts.enums import AgentActionName
from gwas_agentic_ai.contracts.llm import PromptRecordV1
from gwas_agentic_ai.contracts.provenance import (
    GitRepositoryStateV1,
    HumanInterventionV1,
    ModelIdentityV1,
    RunManifestV2,
)
from gwas_agentic_ai.contracts.supervisor import (
    TERMINAL_STAGES,
    DecisionKind,
    HumanReviewDecisionV1,
    ProviderAttemptV1,
    ProviderCallRecordV1,
    ProviderErrorKind,
    ReviewDecisionKind,
    ReviewGate,
    ReviewRequestedVia,
    StageGateStatus,
    SupervisorDecisionRecordV1,
    SupervisorGuardrailDecisionV1,
    SupervisorPolicyV1,
    SupervisorProposalV1,
    SupervisorStateV1,
    SupervisorVerdict,
    TerminalReason,
    WorkflowStage,
)
from gwas_agentic_ai.guardrails.supervisor import evaluate, pre_decision
from gwas_agentic_ai.llm.provider import LLMProvider, StructuredGenerationRequestV1, StructuredGenerationResultV1
from gwas_agentic_ai.orchestration.actions import ACTION_REGISTRY
from gwas_agentic_ai.provenance.machine import collect_machine_environment
from gwas_agentic_ai.provenance.pins import pin_status
from gwas_agentic_ai.provenance.run_store import RunDirectory, RunStore

from .artifacts import artifact_ref, verify_artifact, write_contract
from .context import PromptTemplate, build_context, context_sha256, proposal_schema, render_prompt
from .decision_log import DecisionLog, verify_decision_log
from .errors import ReviewDecisionError, SupervisorIntegrityError, SupervisorStateError
from .executor import ExecutionResult, SupervisorTools, ToolExecutor
from .hashing import canonical_sha256
from .inputs import SupervisorRunInputsV1
from .report import build_report, render_markdown
from .report_html import render_html
from .review import build_pending_review, validate_decision
from .router import available_actions, required_input_ids
from .state import StepOutcome, apply_review_decision, apply_step, initial_state, state_sha256

FORCED_IDENTITY = "supervisor:deterministic-policy"
_HUB_ROOT = Path(__file__).resolve().parents[3]
_UNAVAILABLE = {ProviderErrorKind.UNAVAILABLE, ProviderErrorKind.TIMEOUT}


@dataclass(frozen=True)
class SupervisorRunResult:
    run_id: str
    stage: WorkflowStage
    terminal_reason: TerminalReason | None
    state_sha256: str
    run_dir: Path
    pending_review: HumanReviewRequestV1 | None

    @property
    def paused(self) -> bool:
        return self.stage == WorkflowStage.AWAITING_HUMAN_REVIEW


@dataclass(frozen=True)
class _Proposal:
    proposal: SupervisorProposalV1 | None
    call: ProviderCallRecordV1
    failures: int


def _utc_now() -> datetime:
    return datetime.now(UTC)


class Supervisor:
    """Bounded AI control plane. Construct with start() for a new run or open() to resume a paused run."""

    def __init__(
        self,
        *,
        store: RunStore,
        run: RunDirectory,
        inputs: SupervisorRunInputsV1,
        inputs_ref: ArtifactRefV1,
        policy: SupervisorPolicyV1,
        policy_ref: ArtifactRefV1,
        provider: LLMProvider,
        tools: SupervisorTools,
        prompt: PromptTemplate,
        state: SupervisorStateV1,
        now: Callable[[], datetime],
    ) -> None:
        prompt.require(policy)
        self._store = store
        self._run = run
        self._inputs = inputs
        self._inputs_ref = inputs_ref
        self._policy = policy
        self._policy_ref = policy_ref
        self._provider = provider
        self._prompt = prompt
        self._now = now
        self._state = state
        self._log = DecisionLog(self.supervisor_dir / "decisions.jsonl", run_id=state.run_id)
        self._executor = ToolExecutor(tools=tools, inputs=inputs, policy=policy, run_dir=run.path, now=now)

    # -- construction ---------------------------------------------------------------------------
    @classmethod
    def start(
        cls,
        *,
        store: RunStore,
        inputs: SupervisorRunInputsV1,
        policy: SupervisorPolicyV1,
        provider: LLMProvider,
        tools: SupervisorTools,
        prompt: PromptTemplate | None = None,
        now: Callable[[], datetime] = _utc_now,
    ) -> "Supervisor":
        prompt = prompt or PromptTemplate.load()
        prompt.require(policy)
        verify_artifact(inputs.summary_statistics)
        if inputs.build_metadata is not None:
            verify_artifact(inputs.build_metadata)
        run = store.create(inputs.run_id)
        directory = run.path / "supervisor"
        inputs_ref = write_contract(inputs, directory / "inputs.json",
                                    artifact_id=f"{inputs.run_id}:supervisor-inputs", role="supervisor_inputs")
        policy_ref = write_contract(policy, directory / "policy.json",
                                    artifact_id=f"{inputs.run_id}:supervisor-policy", role="supervisor_policy")
        initial = [("summary_statistics", inputs.summary_statistics)]
        if inputs.build_metadata is not None:
            initial.append(("build_metadata", inputs.build_metadata))
        state = initial_state(run_id=inputs.run_id, policy=policy, policy_sha256=policy_ref.sha256,
                              inputs_sha256=inputs_ref.sha256, inputs=initial,
                              execution_modes=tools.execution_modes)
        supervisor = cls(store=store, run=run, inputs=inputs, inputs_ref=inputs_ref, policy=policy,
                         policy_ref=policy_ref, provider=provider, tools=tools, prompt=prompt, state=state, now=now)
        supervisor._persist(state, index=0)
        supervisor._write_provider_records()
        return supervisor

    @classmethod
    def open(
        cls,
        *,
        store: RunStore,
        run_id: str,
        provider: LLMProvider,
        tools: SupervisorTools,
        prompt: PromptTemplate | None = None,
        now: Callable[[], datetime] = _utc_now,
    ) -> "Supervisor":
        """Reload a persisted run, verifying inputs, policy, state, and the decision-log chain."""
        path = store.root / run_id
        directory = path / "supervisor"
        state = SupervisorStateV1.model_validate_json((directory / "state.json").read_text(encoding="utf-8"))
        inputs_path, policy_path = directory / "inputs.json", directory / "policy.json"
        inputs_ref = artifact_ref(inputs_path, artifact_id=f"{run_id}:supervisor-inputs", role="supervisor_inputs")
        policy_ref = artifact_ref(policy_path, artifact_id=f"{run_id}:supervisor-policy", role="supervisor_policy")
        if inputs_ref.sha256 != state.inputs_sha256 or policy_ref.sha256 != state.policy_sha256:
            raise SupervisorIntegrityError("run inputs or policy changed since the run started")
        records = verify_decision_log(directory / "decisions.jsonl", run_id=run_id)
        if records and records[-1].state_after_sha256 != state_sha256(state):
            raise SupervisorIntegrityError("persisted state does not match the decision log head")
        if tools.execution_modes != state.execution_modes:
            raise SupervisorIntegrityError("declared tool execution modes differ from those recorded for this run")
        inputs = SupervisorRunInputsV1.model_validate_json(inputs_path.read_text(encoding="utf-8"))
        policy = SupervisorPolicyV1.model_validate_json(policy_path.read_text(encoding="utf-8"))
        created = records[0].recorded_at if records else now()
        run = RunDirectory(run_id=run_id, path=path, created_at=created.isoformat())
        return cls(store=store, run=run, inputs=inputs, inputs_ref=inputs_ref, policy=policy,
                   policy_ref=policy_ref, provider=provider, tools=tools,
                   prompt=prompt or PromptTemplate.load(), state=state, now=now)

    # -- public API -----------------------------------------------------------------------------
    @property
    def state(self) -> SupervisorStateV1:
        return self._state

    @property
    def supervisor_dir(self) -> Path:
        return self._run.path / "supervisor"

    def run(self) -> SupervisorRunResult:
        while True:
            if self._state.stage in TERMINAL_STAGES:
                self._finalize()
                return self._result()
            if self._state.stage == WorkflowStage.AWAITING_HUMAN_REVIEW:
                return self._result()
            self._step()

    def step(self) -> SupervisorRunResult:
        """Advance exactly one bounded step (decision benchmarking); no-op when terminal or paused."""
        if self._state.stage in TERMINAL_STAGES:
            self._finalize()
        elif self._state.stage != WorkflowStage.AWAITING_HUMAN_REVIEW:
            self._step()
            if self._state.stage in TERMINAL_STAGES:
                self._finalize()
        return self._result()

    def resume(self, decision: HumanReviewDecisionV1) -> SupervisorRunResult:
        """Apply an external human-review decision, then continue the bounded loop."""
        state = self._state
        paused = state_sha256(state)
        if self._log.last_state_after_sha256 not in {None, paused}:
            raise SupervisorIntegrityError("paused state does not match the decision log head")
        validate_decision(state=state, paused_state_sha256=paused, decision=decision, policy=self._policy)
        verified: list[ArtifactRefV1] = []
        if decision.decision == ReviewDecisionKind.PROVIDE_NEW_INPUT:
            try:
                verify_artifact(decision.new_inputs[0])
            except SupervisorIntegrityError as exc:
                raise ReviewDecisionError(f"new input failed verification: {exc}") from exc
            verified = list(decision.new_inputs)
        new = apply_review_decision(state, decision, self._policy, verified_new_inputs=verified)
        self._record(
            before=state, after=new, kind=DecisionKind.HUMAN_REVIEW_RESUME, available=[],
            review_decision=decision, output_artifacts=verified,
        )
        return self.run()

    # -- one bounded step -----------------------------------------------------------------------
    def _step(self) -> None:
        state = self._state
        available = available_actions(state, self._policy)
        pre = pre_decision(state, self._policy, self._provider.endpoint)
        if pre is not None:
            self._apply(state, available, StepOutcome(DecisionKind.POLICY_PRE_STOP, guardrail=pre,
                                                      terminal_reason=pre.terminal_reason))
            return
        proposed: _Proposal | None = None
        if len(available) == 1:
            kind = DecisionKind.FORCED_SINGLE_ACTION
            action = self._materialise(state, available[0], FORCED_IDENTITY,
                                       "single legal transition; deterministic execution without a provider call",
                                       ids=required_input_ids(state, self._policy, available[0]) or [])
        else:
            kind = DecisionKind.PROVIDER_PROPOSAL
            proposed = self._propose(state, available)
            if proposed.proposal is None:
                self._provider_fallback(state, available, proposed)
                return
            requested_by = f"supervisor:{self._provider.name}" + (
                f"/{self._provider.model}" if self._provider.model else ""
            )
            action = self._materialise(state, proposed.proposal.action, requested_by, proposed.proposal.reason,
                                       ids=list(proposed.proposal.input_artifact_ids), from_provider=True)

        verdict = evaluate(state, action, self._policy, verify=verify_artifact)
        extra = {"provider_calls": len(proposed.call.attempts) if proposed else 0,
                 "invalid_outputs": proposed.failures if proposed else 0}
        if verdict.verdict == SupervisorVerdict.BLOCK:
            terminal = None
            if state.counters.consecutive_blocks + 1 >= self._policy.max_consecutive_blocks:
                terminal = TerminalReason.AGENT_NON_CONVERGENT
                verdict = verdict.model_copy(update={
                    "rule_id": f"{verdict.rule_id}+G12_CONSECUTIVE_BLOCKS", "terminal_reason": terminal,
                })
            outcome = StepOutcome(kind, action=action, guardrail=verdict, terminal_reason=terminal, **extra)
        elif verdict.verdict == SupervisorVerdict.STOP:
            outcome = StepOutcome(kind, action=action, guardrail=verdict,
                                  terminal_reason=verdict.terminal_reason or TerminalReason.INTEGRITY_FAILURE,
                                  **extra)
        elif verdict.verdict == SupervisorVerdict.HUMAN_REVIEW:
            gate_ids = self._gate_artifacts_for(state, verdict.review_gate)
            pending = build_pending_review(
                state=state, policy=self._policy, gate=verdict.review_gate, via=ReviewRequestedVia.GUARDRAIL,
                summary=f"{verdict.rule_id}: {verdict.reason}", concerns_action=action.action,
                gate_artifact_ids=gate_ids, requested_at=self._now(),
            )
            outcome = StepOutcome(kind, action=action, guardrail=verdict, pending_review=pending, **extra)
        elif action.action == AgentActionName.REQUEST_HUMAN_REVIEW:
            outcome = StepOutcome(kind, action=action, guardrail=verdict,
                                  pending_review=self._review_for_request(state, proposed), **extra)
        elif action.action == AgentActionName.STOP:
            if state.open_gate is not None and state.open_gate.gate == StageGateStatus.STOP:
                terminal = TerminalReason.SCIENTIFIC_GATE_STOP
            elif state.stage == WorkflowStage.REPORT_GENERATED:
                terminal = TerminalReason.WORKFLOW_COMPLETE
            else:
                terminal = TerminalReason.AGENT_STOP
            outcome = StepOutcome(kind, action=action, guardrail=verdict, terminal_reason=terminal, **extra)
        else:
            result = self._executor.execute(state, action)
            terminal = result.terminal_reason
            failed = result.observation.status == ObservationStatus.FAILED
            if terminal is None and failed and not result.observation.retryable:
                terminal = TerminalReason.TOOL_FAILURE
            outcome = StepOutcome(
                kind, action=action, guardrail=verdict, observation=result.observation, produced=result.produced,
                stage_result=result.stage_result, terminal_reason=terminal,
                failures=tuple(result.observation.errors) if failed else (),
                **extra,
            )
            self._apply(state, available, outcome, proposed=proposed, execution=result)
            return
        self._apply(state, available, outcome, proposed=proposed)

    def _materialise(
        self, state: SupervisorStateV1, action: AgentActionName, requested_by: str, reason: str,
        *, ids: list[str], from_provider: bool = False,
    ) -> AgentActionV1:
        sequence = state.step + 1
        return AgentActionV1(
            action_id=f"{state.run_id}:step-{sequence:03d}",
            run_id=state.run_id,
            sequence=sequence,
            action=action,
            requested_by=requested_by,
            reason=reason,
            input_contract=ACTION_REGISTRY[action].input_contract,
            input_artifact_ids=ids,
            parameters={},
            selected_at=self._now(),
            prompt_version=f"{self._prompt.template_id}@{self._prompt.version}" if from_provider else None,
        )

    def _propose(self, state: SupervisorStateV1, available: list[AgentActionName]) -> _Proposal:
        context = build_context(state, self._policy)
        schema = proposal_schema(available)
        system, user, prompt_sha = render_prompt(self._prompt, context)
        prompt_record_sha = self._write_prompt_record(state, system, user, schema, prompt_sha, context)
        attempts: list[ProviderAttemptV1] = []
        proposal: SupervisorProposalV1 | None = None
        for attempt in range(self._policy.max_llm_retries + 1):
            request = StructuredGenerationRequestV1(
                run_id=state.run_id, step=state.step + 1, attempt=attempt,
                prompt_template_id=self._prompt.template_id, prompt_template_version=self._prompt.version,
                prompt_template_sha256=self._prompt.sha256, system_prompt=system, user_prompt=user,
                prompt_sha256=prompt_sha, json_schema=schema, parameters=dict(self._policy.provider_parameters),
                timeout_seconds=self._policy.provider_timeout_seconds,
            )
            started = time.monotonic()
            try:
                result = self._provider.generate_structured(request)
            except Exception as exc:  # noqa: BLE001 - any provider failure is recorded and fails closed
                result = StructuredGenerationResultV1(error=ProviderErrorKind.UNAVAILABLE,
                                                      error_message=f"{type(exc).__name__}: {exc}")
            latency = result.latency_ms or (time.monotonic() - started) * 1000
            error, parse_error = result.error, None
            if error == ProviderErrorKind.NONE:
                try:
                    proposal = SupervisorProposalV1.model_validate(result.parsed_json)
                except ValidationError as exc:
                    error, parse_error = ProviderErrorKind.SCHEMA_INVALID, str(exc)[:4000]
            attempts.append(ProviderAttemptV1(
                attempt=attempt, prompt_sha256=prompt_sha, raw_response=result.raw_text, error=error,
                error_message=result.error_message, parse_error=parse_error, latency_ms=latency,
                input_tokens=result.input_tokens, output_tokens=result.output_tokens,
                provider_metadata={**result.provider_metadata, "prompt_record_sha256": prompt_record_sha},
            ))
            if proposal is not None:
                break
        call = ProviderCallRecordV1(
            provider=self._provider.name, model=self._provider.model, endpoint=self._provider.endpoint,
            parameters=dict(self._policy.provider_parameters), prompt_template_id=self._prompt.template_id,
            prompt_template_version=self._prompt.version, prompt_template_sha256=self._prompt.sha256,
            context_sha256=context_sha256(context), json_schema_sha256=canonical_sha256(schema),
            attempts=attempts,
        )
        return _Proposal(proposal, call, sum(1 for item in attempts if item.error != ProviderErrorKind.NONE))

    def _write_prompt_record(self, state: SupervisorStateV1, system: str, user: str, schema: dict,
                             prompt_sha: str, context: dict) -> str:
        """Hashed per-step side file with the exact prompts and schema (enables offline replay/re-scoring)."""
        step = state.step + 1
        record = PromptRecordV1(
            run_id=state.run_id, step=step, prompt_template_id=self._prompt.template_id,
            prompt_template_version=self._prompt.version, prompt_template_sha256=self._prompt.sha256,
            system_prompt=system, user_prompt=user, json_schema=schema, prompt_sha256=prompt_sha,
            context_sha256=context_sha256(context), json_schema_sha256=canonical_sha256(schema),
        )
        ref = write_contract(record, self.supervisor_dir / "prompts" / f"step-{step:03d}.json",
                             artifact_id=f"{state.run_id}:prompt-step-{step:03d}", role="supervisor_prompt_record")
        return ref.sha256

    def _write_provider_records(self) -> None:
        """Persist provider configuration/classification records when the provider exposes them."""
        records = getattr(self._provider, "provenance_records", None)
        if not callable(records):
            return
        for name, record in records().items():
            path = self.supervisor_dir / "provider" / f"{name}.json"
            if not path.exists():
                write_contract(record, path, artifact_id=f"{self._state.run_id}:{name}", role=name)

    def _verify_provider_identity(self) -> str | None:
        """Post-run provider identity check (digest/classification); any failure is an integrity failure."""
        verify = getattr(self._provider, "verify_identity", None)
        if not callable(verify):
            return None
        try:
            verify()
        except Exception as exc:  # noqa: BLE001 - an unverifiable identity fails closed
            return f"provider identity check failed: {type(exc).__name__}: {exc}"
        return None

    def _provider_runtime(self) -> dict | None:
        """Provider runtime facts for the machine record (server version, model placement); best effort."""
        runtime = getattr(self._provider, "runtime_info", None)
        if not callable(runtime):
            return None
        try:
            return runtime()
        except Exception:  # noqa: BLE001 - descriptive only; absence is recorded as no placement
            return None

    def _provider_fallback(self, state: SupervisorStateV1, available: list[AgentActionName], proposed: _Proposal) -> None:
        extra = {"provider_calls": len(proposed.call.attempts), "invalid_outputs": proposed.failures}
        version = f"{self._policy.policy_id}@{self._policy.policy_version}"
        if all(item.error in _UNAVAILABLE for item in proposed.call.attempts):
            verdict = SupervisorGuardrailDecisionV1(
                verdict=SupervisorVerdict.STOP, rule_id="PROVIDER_UNAVAILABLE", policy_version=version,
                reason="provider unavailable for every bounded attempt", terminal_reason=TerminalReason.MODEL_UNAVAILABLE,
            )
            outcome = StepOutcome(DecisionKind.PROVIDER_FAILURE_FALLBACK, guardrail=verdict,
                                  terminal_reason=TerminalReason.MODEL_UNAVAILABLE, **extra)
        else:
            verdict = SupervisorGuardrailDecisionV1(
                verdict=SupervisorVerdict.HUMAN_REVIEW, rule_id="PROVIDER_RETRY_LIMIT", policy_version=version,
                reason=f"no valid structured proposal after {len(proposed.call.attempts)} attempts",
                review_gate=ReviewGate.MODEL_OUTPUT_FAILURE,
            )
            pending = build_pending_review(
                state=state, policy=self._policy, gate=ReviewGate.MODEL_OUTPUT_FAILURE,
                via=ReviewRequestedVia.PROVIDER_FAILURE, summary=verdict.reason, concerns_action=None,
                gate_artifact_ids=[], requested_at=self._now(),
            )
            outcome = StepOutcome(DecisionKind.PROVIDER_FAILURE_FALLBACK, guardrail=verdict,
                                  pending_review=pending, **extra)
        self._apply(state, available, outcome, proposed=proposed)

    def _gate_artifacts_for(self, state: SupervisorStateV1, gate: ReviewGate | None) -> list[str]:
        result = next((item for item in reversed(state.stage_results) if item.gate_key == gate), None)
        return list(result.artifact_ids) if result else []

    def _review_for_request(self, state: SupervisorStateV1, proposed: _Proposal | None):
        open_gate = state.open_gate
        if open_gate is not None and open_gate.gate == StageGateStatus.HUMAN_REVIEW:
            observation = next(item for item in state.observations if item.observation_id == open_gate.observation_id)
            reason = None
            if open_gate.gate_key == ReviewGate.BUILD_GATE:
                reason = _build_review_reason(observation.structured_result)
            return build_pending_review(
                state=state, policy=self._policy, gate=open_gate.gate_key, via=ReviewRequestedVia.SCIENTIFIC_GATE,
                summary=f"{open_gate.rule_id}: {open_gate.reason}", concerns_action=open_gate.action,
                gate_artifact_ids=list(open_gate.artifact_ids), requested_at=self._now(), reason=reason,
            )
        model_reason = proposed.proposal.review_reason if proposed and proposed.proposal else None
        return build_pending_review(
            state=state, policy=self._policy, gate=ReviewGate.AGENT_REQUESTED, via=ReviewRequestedVia.PROVIDER_PROPOSAL,
            summary="The Supervisor requested human review; no scientific gate is open.", concerns_action=None,
            gate_artifact_ids=[], requested_at=self._now(), reason=model_reason,
        )

    # -- state + provenance -------------------------------------------------------------------
    def _apply(
        self, state: SupervisorStateV1, available: list[AgentActionName], outcome: StepOutcome,
        *, proposed: _Proposal | None = None, execution: ExecutionResult | None = None,
    ) -> None:
        new = apply_step(state, outcome, self._policy)
        self._record(
            before=state, after=new, kind=outcome.decision_kind, available=available,
            provider_call=proposed.call if proposed else None,
            proposal=proposed.proposal if proposed else None,
            action=outcome.action, guardrail=outcome.guardrail,
            dispatched_tool=execution.dispatched_tool if execution else None,
            tool_identity=execution.tool_identity if execution else None,
            observation=outcome.observation,
            output_artifacts=[ref for _, ref in outcome.produced],
            review_request=outcome.pending_review.request if outcome.pending_review else None,
        )

    def _record(self, *, before: SupervisorStateV1, after: SupervisorStateV1, kind: DecisionKind,
                available: list[AgentActionName], **fields) -> None:
        self._persist(after, index=self._log.next_sequence)
        record = SupervisorDecisionRecordV1(
            run_id=after.run_id,
            sequence=self._log.next_sequence,
            step=after.step,
            recorded_at=self._now(),
            decision_kind=kind,
            state_before_sha256=state_sha256(before),
            stage_before=before.stage,
            available_actions=available,
            state_after_sha256=state_sha256(after),
            stage_after=after.stage,
            terminal_reason=after.terminal_reason,
            counters=after.counters,
            previous_record_sha256=self._log.head_sha256,
            **fields,
        )
        self._log.append(record)
        self._state = after

    def _persist(self, state: SupervisorStateV1, *, index: int) -> None:
        """Write the current state and an immutable snapshot named by its decision-record number."""
        directory = self.supervisor_dir
        (directory / "states").mkdir(parents=True, exist_ok=True)
        body = state.model_dump_json(indent=2)
        (directory / "states" / f"state-{index:04d}.json").write_text(body, encoding="utf-8")
        (directory / "state.json").write_text(body, encoding="utf-8")
        if state.pending_review is not None:
            (directory / "review_request.json").write_text(
                state.pending_review.request.model_dump_json(indent=2), encoding="utf-8")

    def _result(self) -> SupervisorRunResult:
        state = self._state
        return SupervisorRunResult(
            run_id=state.run_id, stage=state.stage, terminal_reason=state.terminal_reason,
            state_sha256=state_sha256(state), run_dir=self._run.path,
            pending_review=state.pending_review.request if state.pending_review else None,
        )

    # -- terminal provenance --------------------------------------------------------------------
    def _finalize(self) -> None:
        if (self._run.path / ".finalized").exists():
            return
        identity_error = self._verify_provider_identity()
        self._write_provider_records()
        state = self._state
        directory = self.supervisor_dir
        now = self._now()
        report = build_report(state, kind="FINAL", generated_at=now, run_dir=self._run.path)
        report_ref = write_contract(report, directory / "final_report.json",
                                    artifact_id=f"{state.run_id}:final-report", role="supervisor_final_report")
        (directory / "final_report.md").write_text(render_markdown(report), encoding="utf-8")
        (directory / "final_report.html").write_text(render_html(report), encoding="utf-8")
        report_views = [
            artifact_ref(directory / name, artifact_id=f"{state.run_id}:final-report-{suffix}", role=f"supervisor_final_report_{suffix}")
            for name, suffix in (("final_report.md", "md"), ("final_report.html", "html"))
        ]
        log_ref = artifact_ref(directory / "decisions.jsonl", artifact_id=f"{state.run_id}:decision-log",
                               role="supervisor_decision_log")
        state_ref = artifact_ref(directory / "state.json", artifact_id=f"{state.run_id}:final-state",
                                 role="supervisor_state")
        hub = pin_status("gwas-agentic-ai", _HUB_ROOT, pins={})
        records = verify_decision_log(directory / "decisions.jsonl", run_id=state.run_id)
        requests = {item.review_id: item for item in state.review_requests}
        tools = {}
        for observation in state.observations:
            if observation.tool is not None:
                tools[(observation.tool.name, observation.tool.version)] = observation.tool
        models = []
        if any(record.provider_call for record in records) and self._provider.model:
            models.append(ModelIdentityV1(
                provider=self._provider.name, model=self._provider.model,
                endpoint_classification=self._provider.endpoint.value,
                prompt_version=f"{self._prompt.template_id}@{self._prompt.version}",
                parameters=dict(self._policy.provider_parameters),
            ))
        manifest = RunManifestV2(
            run_id=state.run_id,
            created_at=records[0].recorded_at if records else now,
            completed_at=now,
            git_repositories=[GitRepositoryStateV1(
                repository="gwas-agentic-ai", commit=hub.get("observed_commit") or "unknown",
                dirty=bool(hub.get("dirty")),
            )],
            inputs=[ref for role, artifact_id in state.current_roles.items()
                    if role in {"summary_statistics", "build_metadata"}
                    for ref in [state.artifacts[artifact_id]]],
            config_artifact=self._inputs_ref,
            machine=collect_machine_environment(runtime=self._provider_runtime()),
            tools=list(tools.values()),
            models=models,
            actions=list(state.actions),
            artifacts=[self._policy_ref, log_ref, state_ref, report_ref, *report_views,
                       *[state.artifacts[key] for key in sorted(state.artifacts)]],
            warnings=list(state.warnings),
            errors=[*state.failures, *([identity_error] if identity_error else [])],
            human_interventions=[
                HumanInterventionV1(
                    intervention_id=item.decision_id, review_request=requests[item.review_id],
                    decision=item.decision.value, decided_by=item.reviewer_id, decided_at=item.decided_at,
                    rationale=item.rationale,
                )
                for item in state.review_decisions
            ],
        )
        manifest_ref = write_contract(manifest, directory / "run_manifest.json",
                                      artifact_id=f"{state.run_id}:run-manifest", role="run_manifest")
        self._store.finalize(
            self._run, kind="supervisor",
            status=state.stage.value if identity_error is None else f"{state.stage.value}:PROVIDER_INTEGRITY_FAILURE",
            provenance={
                "run_manifest": manifest_ref.model_dump(mode="json"),
                "decision_log": log_ref.model_dump(mode="json"),
                "decision_log_head_sha256": self._log.head_sha256,
                "decision_records": len(records),
                "final_state_sha256": state_sha256(state),
                "terminal_reason": state.terminal_reason.value if state.terminal_reason else None,
                "provider_identity_verified": identity_error is None,
            },
        )
        if identity_error is not None:
            raise SupervisorIntegrityError(identity_error)


def _build_review_reason(structured: dict) -> HumanReviewReason | None:
    status = structured.get("status")
    return {
        "UNKNOWN": HumanReviewReason.UNKNOWN_BUILD,
        "AMBIGUOUS": HumanReviewReason.AMBIGUOUS_BUILD,
        "CONFLICT": HumanReviewReason.CONFLICTING_BUILD_EVIDENCE,
        "RESOLVED": HumanReviewReason.INSUFFICIENT_BUILD_CONFIDENCE,
    }.get(status)
