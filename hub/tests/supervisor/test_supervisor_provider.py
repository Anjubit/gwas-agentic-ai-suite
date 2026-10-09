"""Provider abstraction: transport-only structured generation with typed errors and bounded context."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.supervisor import EndpointClassification, ProviderErrorKind, TerminalReason
from gwas_agentic_ai.llm.provider import StructuredGenerationResultV1, parse_structured_text
from gwas_agentic_ai.llm.scripted import CONTEXT_PREFIX, DeterministicBaselineProvider, ReplayProvider, ScriptedProvider
from tests.supervisor_helpers import ActionScript, start


@pytest.mark.parametrize("raw,kind", [
    (None, ProviderErrorKind.EMPTY), ("  ", ProviderErrorKind.EMPTY),
    ("{not json", ProviderErrorKind.MALFORMED_JSON), ("[1, 2]", ProviderErrorKind.MALFORMED_JSON),
])
def test_parse_returns_typed_errors_without_repair(raw, kind):
    result = parse_structured_text(raw)
    assert result.error == kind and result.parsed_json is None and result.raw_text == raw


def test_parse_returns_object_and_keeps_raw_text():
    result = parse_structured_text('{"action": "STOP", "reason": "done"}')
    assert result.error == ProviderErrorKind.NONE and result.parsed_json["action"] == "STOP"
    assert result.raw_text == '{"action": "STOP", "reason": "done"}'


def test_result_contract_binds_parsed_json_to_success():
    with pytest.raises(ValidationError):
        StructuredGenerationResultV1(error=ProviderErrorKind.NONE)
    with pytest.raises(ValidationError):
        StructuredGenerationResultV1(error=ProviderErrorKind.TIMEOUT, parsed_json={})


@pytest.mark.parametrize("provider", [ScriptedProvider([]), ReplayProvider([]), DeterministicBaselineProvider()])
def test_providers_expose_identity_for_provenance(provider):
    assert provider.name and isinstance(provider.endpoint, EndpointClassification)
    assert callable(provider.generate_structured)


def test_no_provider_selects_a_model_by_default():
    assert DeterministicBaselineProvider.model is None
    assert ReplayProvider([]).model is None


class RaisingProvider(ScriptedProvider):
    def generate_structured(self, request):
        self.requests.append(request)
        raise ConnectionError("socket closed")


def test_provider_exceptions_fail_closed_as_unavailable(tmp_path):
    provider = RaisingProvider([])
    result = start(tmp_path, provider).run()
    assert result.terminal_reason == TerminalReason.MODEL_UNAVAILABLE
    assert len(provider.requests) == 3  # one call plus two bounded retries


def test_request_carries_only_bounded_context_and_schema(tmp_path):
    provider = ActionScript([("STOP",)])
    start(tmp_path, provider).run()
    request = provider.requests[0]
    context = json.loads(request.user_prompt[len(CONTEXT_PREFIX):])
    assert set(context) == {"run_id", "stage", "step", "max_steps", "available_actions", "action_inputs",
                            "artifacts", "stage_results", "open_gate", "recent_observations", "counters",
                            "review_history"}
    assert request.json_schema["properties"]["action"]["enum"] == ["RESOLVE_BUILD", "REQUEST_HUMAN_REVIEW", "STOP"]
    assert request.json_schema["additionalProperties"] is False
    assert str(tmp_path) not in request.user_prompt and "file://" not in request.user_prompt
    assert request.parameters == {"temperature": 0, "seed": 42, "max_output_tokens": 300}
