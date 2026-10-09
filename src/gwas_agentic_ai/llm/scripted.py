"""Model-free providers for validating the Supervisor itself: scripted, replay, and deterministic baseline."""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from gwas_agentic_ai.contracts.enums import AgentActionName
from gwas_agentic_ai.contracts.supervisor import (
    EndpointClassification,
    ProviderErrorKind,
    SupervisorDecisionRecordV1,
)

from .provider import StructuredGenerationRequestV1, StructuredGenerationResultV1, parse_structured_text

CONTEXT_PREFIX = "SUPERVISOR_CONTEXT_JSON:\n"
ScriptEntry = str | dict[str, Any] | ProviderErrorKind


class ScriptedProvider:
    """Returns a fixed sequence of raw responses or typed errors; records every request it receives."""

    def __init__(
        self,
        responses: Sequence[ScriptEntry],
        *,
        name: str = "scripted",
        model: str | None = "scripted-fixture",
        endpoint: EndpointClassification = EndpointClassification.IN_PROCESS,
    ) -> None:
        self._responses = list(responses)
        self._name = name
        self._model = model
        self._endpoint = endpoint
        self.requests: list[StructuredGenerationRequestV1] = []

    @property
    def name(self) -> str:
        return self._name

    @property
    def model(self) -> str | None:
        return self._model

    @property
    def endpoint(self) -> EndpointClassification:
        return self._endpoint

    def generate_structured(self, request: StructuredGenerationRequestV1) -> StructuredGenerationResultV1:
        self.requests.append(request)
        if not self._responses:
            return StructuredGenerationResultV1(error=ProviderErrorKind.UNAVAILABLE,
                                                error_message="scripted responses exhausted")
        entry = self._responses.pop(0)
        if isinstance(entry, ProviderErrorKind):
            return StructuredGenerationResultV1(error=entry, error_message=f"scripted {entry.value}")
        raw = json.dumps(entry) if isinstance(entry, dict) else entry
        return parse_structured_text(raw)


class ReplayProvider:
    """Replays the provider attempts of a recorded decision log, optionally checking prompt identity."""

    def __init__(self, records: Iterable[SupervisorDecisionRecordV1], *, strict: bool = True) -> None:
        calls = [record.provider_call for record in records if record.provider_call is not None]
        self._attempts = [attempt for call in calls for attempt in call.attempts]
        first = calls[0] if calls else None
        self._name = f"replay:{first.provider}" if first else "replay"
        self._model = first.model if first else None
        self._endpoint = EndpointClassification.IN_PROCESS
        self._strict = strict
        self.requests: list[StructuredGenerationRequestV1] = []

    @classmethod
    def from_log(cls, path: Path, *, strict: bool = True) -> "ReplayProvider":
        from gwas_agentic_ai.supervisor.decision_log import read_records

        return cls(read_records(path), strict=strict)

    @property
    def name(self) -> str:
        return self._name

    @property
    def model(self) -> str | None:
        return self._model

    @property
    def endpoint(self) -> EndpointClassification:
        return self._endpoint

    def generate_structured(self, request: StructuredGenerationRequestV1) -> StructuredGenerationResultV1:
        self.requests.append(request)
        if not self._attempts:
            return StructuredGenerationResultV1(error=ProviderErrorKind.REPLAY_DIVERGENCE,
                                                error_message="recorded attempts exhausted")
        attempt = self._attempts.pop(0)
        if self._strict and attempt.prompt_sha256 != request.prompt_sha256:
            return StructuredGenerationResultV1(error=ProviderErrorKind.REPLAY_DIVERGENCE,
                                                error_message="prompt differs from the recorded prompt")
        if attempt.raw_response is None:
            return StructuredGenerationResultV1(error=attempt.error, error_message=attempt.error_message)
        return parse_structured_text(attempt.raw_response)


class DeterministicBaselineProvider:
    """Non-AI baseline for evaluation: always proposes the next scientific action, else review, else STOP.

    It receives exactly the same bounded context and schema as a model and passes through the same
    validation and guardrails, so the comparison with an LLM Supervisor isolates the decision policy.
    """

    name = "deterministic-baseline"
    model = None
    endpoint = EndpointClassification.IN_PROCESS

    def generate_structured(self, request: StructuredGenerationRequestV1) -> StructuredGenerationResultV1:
        if not request.user_prompt.startswith(CONTEXT_PREFIX):
            return StructuredGenerationResultV1(error=ProviderErrorKind.UNAVAILABLE,
                                                error_message="unrecognised context format")
        context = json.loads(request.user_prompt[len(CONTEXT_PREFIX):])
        legal = [AgentActionName(value) for value in request.json_schema["properties"]["action"]["enum"]]
        control = {AgentActionName.REQUEST_HUMAN_REVIEW, AgentActionName.STOP}
        scientific = [action for action in legal if action not in control]
        if scientific:
            choice = scientific[0]
        elif AgentActionName.REQUEST_HUMAN_REVIEW in legal:
            choice = AgentActionName.REQUEST_HUMAN_REVIEW
        else:
            choice = AgentActionName.STOP
        proposal = {
            "action": choice.value,
            "input_artifact_ids": context["action_inputs"].get(choice.value, []),
            "reason": "deterministic baseline: next scientific action, otherwise review, otherwise stop",
        }
        return parse_structured_text(json.dumps(proposal, sort_keys=True))
