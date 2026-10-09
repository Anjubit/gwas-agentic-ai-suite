from __future__ import annotations

from gwas_agentic_ai.contracts.supervisor import (
    DecisionKind,
    ProviderErrorKind,
    ReviewGate,
    TerminalReason,
    WorkflowStage,
)
from gwas_agentic_ai.llm.provider import StructuredGenerationRequestV1
from gwas_agentic_ai.llm.scripted import ScriptedProvider
from gwas_agentic_ai.supervisor.decision_log import read_records
from tests.supervisor_helpers import ActionScript, actions_taken, happy_script, start


def _request() -> StructuredGenerationRequestV1:
    return StructuredGenerationRequestV1(
        run_id="r", step=1, attempt=0, prompt_template_id="t", prompt_template_version="1",
        prompt_template_sha256="a" * 64, system_prompt="s", user_prompt="u", prompt_sha256="b" * 64,
        json_schema={}, timeout_seconds=1,
    )


def test_scripted_provider_returns_entries_in_order_and_records_requests():
    provider = ScriptedProvider(['{"action": "STOP", "reason": "x"}', ProviderErrorKind.TIMEOUT])
    assert provider.generate_structured(_request()).parsed_json["action"] == "STOP"
    assert provider.generate_structured(_request()).error == ProviderErrorKind.TIMEOUT
    assert provider.generate_structured(_request()).error == ProviderErrorKind.UNAVAILABLE
    assert len(provider.requests) == 3


def test_malformed_response_is_rejected_recorded_and_retried(tmp_path):
    supervisor = start(tmp_path, ActionScript(["{oops", *happy_script()]))
    assert supervisor.run().stage == WorkflowStage.COMPLETED
    first = read_records(supervisor.supervisor_dir / "decisions.jsonl")[0]
    errors = [attempt.error for attempt in first.provider_call.attempts]
    assert errors == [ProviderErrorKind.MALFORMED_JSON, ProviderErrorKind.NONE]
    assert first.provider_call.attempts[0].raw_response == "{oops"
    assert supervisor.state.counters.invalid_provider_outputs == 1


def test_schema_invalid_response_is_rejected(tmp_path):
    supervisor = start(tmp_path, ActionScript([{"action": "RESOLVE_BUILD", "reason": "x", "extra": 1},
                                               *happy_script()]))
    supervisor.run()
    first = read_records(supervisor.supervisor_dir / "decisions.jsonl")[0]
    assert first.provider_call.attempts[0].error == ProviderErrorKind.SCHEMA_INVALID
    assert "extra" in first.provider_call.attempts[0].parse_error


def test_provider_retry_exhaustion_pauses_for_review(tmp_path):
    supervisor = start(tmp_path, ActionScript(["bad", "worse", "{}"]))
    result = supervisor.run()
    assert result.paused
    assert supervisor.state.pending_review.gate == ReviewGate.MODEL_OUTPUT_FAILURE
    record = read_records(supervisor.supervisor_dir / "decisions.jsonl")[-1]
    assert record.decision_kind == DecisionKind.PROVIDER_FAILURE_FALLBACK and len(record.provider_call.attempts) == 3
    assert supervisor.state.actions == []  # nothing executed


def test_provider_unavailable_stops_the_run(tmp_path):
    supervisor = start(tmp_path, ScriptedProvider([ProviderErrorKind.UNAVAILABLE] * 3))
    result = supervisor.run()
    assert result.terminal_reason == TerminalReason.MODEL_UNAVAILABLE
    assert result.stage == WorkflowStage.STOPPED_BY_POLICY


def test_scripted_happy_path(tmp_path):
    supervisor = start(tmp_path, ActionScript(happy_script()))
    assert supervisor.run().terminal_reason == TerminalReason.WORKFLOW_COMPLETE
    assert actions_taken(supervisor)[-1] == "STOP"
