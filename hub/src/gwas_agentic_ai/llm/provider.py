"""Provider-independent structured-generation interface for the Supervisor.

A provider receives only the bounded, redacted Supervisor context plus a JSON schema and returns the raw
response, the parsed JSON object (or a typed error), and call metadata. It never validates or repairs
the proposal: the Supervisor validates SupervisorProposalV1 itself. No model is selected here, and no
code path depends on a model name.
"""

from __future__ import annotations

import json
from typing import Any, Protocol

from pydantic import ConfigDict, Field, model_validator

from gwas_agentic_ai.contracts.base import ContractModel
from gwas_agentic_ai.contracts.supervisor import SHA256_PATTERN, EndpointClassification, ProviderErrorKind

ParameterValue = str | int | float | bool | None


class StructuredGenerationRequestV1(ContractModel):
    model_config = ConfigDict(**{**ContractModel.model_config, "str_strip_whitespace": False})

    schema_version: str = "structured_generation_request.v1"
    run_id: str = Field(min_length=1)
    step: int = Field(ge=0)
    attempt: int = Field(ge=0)
    prompt_template_id: str = Field(min_length=1)
    prompt_template_version: str = Field(min_length=1)
    prompt_template_sha256: str = Field(pattern=SHA256_PATTERN)
    system_prompt: str = Field(min_length=1)
    user_prompt: str = Field(min_length=1)
    prompt_sha256: str = Field(pattern=SHA256_PATTERN)
    json_schema: dict[str, Any]
    parameters: dict[str, ParameterValue] = Field(default_factory=dict)
    timeout_seconds: float = Field(gt=0)


class StructuredGenerationResultV1(ContractModel):
    model_config = ConfigDict(**{**ContractModel.model_config, "str_strip_whitespace": False})

    schema_version: str = "structured_generation_result.v1"
    raw_text: str | None = None
    parsed_json: dict[str, Any] | None = None
    error: ProviderErrorKind = ProviderErrorKind.NONE
    error_message: str | None = None
    latency_ms: float = Field(default=0.0, ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    provider_metadata: dict[str, ParameterValue] = Field(default_factory=dict)

    @model_validator(mode="after")
    def parsed_only_without_error(self) -> "StructuredGenerationResultV1":
        if (self.error == ProviderErrorKind.NONE) != (self.parsed_json is not None):
            raise ValueError("parsed_json is present exactly when error is NONE")
        return self


class LLMProvider(Protocol):
    """Runtime-configurable structured-output provider (scripted, replay, and later local/cloud)."""

    @property
    def name(self) -> str: ...

    @property
    def model(self) -> str | None: ...

    @property
    def endpoint(self) -> EndpointClassification: ...

    def generate_structured(self, request: StructuredGenerationRequestV1) -> StructuredGenerationResultV1: ...


def parse_structured_text(raw: str | None, **metadata: Any) -> StructuredGenerationResultV1:
    """Parse raw provider text into a JSON object without repairing it."""
    if raw is None or not raw.strip():
        return StructuredGenerationResultV1(raw_text=raw, error=ProviderErrorKind.EMPTY,
                                            error_message="empty provider response", **metadata)
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        return StructuredGenerationResultV1(raw_text=raw, error=ProviderErrorKind.MALFORMED_JSON,
                                            error_message=str(exc), **metadata)
    if not isinstance(value, dict):
        return StructuredGenerationResultV1(raw_text=raw, error=ProviderErrorKind.MALFORMED_JSON,
                                            error_message="structured output is not a JSON object", **metadata)
    return StructuredGenerationResultV1(raw_text=raw, parsed_json=value, **metadata)
