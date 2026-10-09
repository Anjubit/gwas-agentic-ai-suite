"""Contracts for model providers: pinned configuration, endpoint classification, and prompt records.

A provider's LOCAL/CLOUD classification never relies on the endpoint URL alone: a model served through a
loopback Ollama daemon can run remotely (cloud tags). LOCAL requires positive evidence of local weights and
the absence of every remote signal; anything else is CLOUD and must pass guardrail G14 before a call.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import ConfigDict, Field, model_validator

from .base import ContractModel
from .supervisor import SHA256_PATTERN, EndpointClassification


class ProviderKind(StrEnum):
    OLLAMA = "OLLAMA"


class SignalSource(StrEnum):
    TAG_SUFFIX = "TAG_SUFFIX"
    API_TAGS = "API_TAGS"
    API_SHOW = "API_SHOW"
    BASE_URL = "BASE_URL"


class SignalIndicates(StrEnum):
    LOCAL = "LOCAL"
    CLOUD = "CLOUD"
    NONE = "NONE"


class OllamaOptionsV1(ContractModel):
    """Decoding options sent explicitly on every call (model Modelfile defaults are never relied on)."""

    schema_version: str = "ollama_options.v1"
    temperature: float = Field(default=0.0, ge=0)
    seed: int = 42
    top_k: int = Field(default=1, ge=1)
    top_p: float = Field(default=1.0, gt=0, le=1)
    presence_penalty: float = 0.0
    num_predict: int = Field(default=300, ge=1)
    num_ctx: int = Field(default=4096, ge=256)

    @model_validator(mode="after")
    def output_fits_context(self) -> "OllamaOptionsV1":
        if self.num_predict >= self.num_ctx:
            raise ValueError("num_predict must be smaller than num_ctx")
        return self


class ProviderConfigV1(ContractModel):
    """Runtime-supplied provider configuration with a pinned model digest. There is no default model."""

    schema_version: str = "provider_config.v1"
    provider: ProviderKind
    model: str = Field(min_length=1)
    expected_digest: str = Field(pattern=SHA256_PATTERN)
    base_url: str = Field(default="http://127.0.0.1:11434", pattern=r"^https?://[^\s/]+(:\d+)?$")
    options: OllamaOptionsV1 = Field(default_factory=OllamaOptionsV1)
    think: bool = False
    keep_alive: str = Field(default="5m", min_length=1)
    probe_timeout_seconds: float = Field(default=10.0, gt=0, le=120)

    @model_validator(mode="after")
    def thinking_is_fixed_off(self) -> "ProviderConfigV1":
        if self.think:
            raise ValueError("thinking mode is fixed off for Supervisor decisions")
        return self


class ClassificationSignalV1(ContractModel):
    schema_version: str = "classification_signal.v1"
    source: SignalSource
    field: str = Field(min_length=1)
    value: str
    indicates: SignalIndicates


class ProviderClassificationV1(ContractModel):
    """Fail-closed LOCAL/CLOUD classification with every signal that produced it."""

    schema_version: str = "provider_classification.v1"
    provider: ProviderKind
    model: str = Field(min_length=1)
    classification: EndpointClassification
    reason: str = Field(min_length=1)
    signals: list[ClassificationSignalV1] = Field(min_length=1)
    digest: str = Field(pattern=SHA256_PATTERN)
    server_version: str = Field(min_length=1)
    base_url: str = Field(min_length=1)
    model_default_parameters: dict[str, str | int | float | bool] = Field(default_factory=dict)
    capabilities: list[str] = Field(default_factory=list)
    probed_at: datetime

    @model_validator(mode="after")
    def local_requires_positive_evidence(self) -> "ProviderClassificationV1":
        if self.classification == EndpointClassification.IN_PROCESS:
            raise ValueError("a networked provider cannot be IN_PROCESS")
        cloud = any(s.indicates == SignalIndicates.CLOUD for s in self.signals)
        local = any(s.indicates == SignalIndicates.LOCAL for s in self.signals)
        if self.classification == EndpointClassification.LOCAL and (cloud or not local):
            raise ValueError("LOCAL requires local-weights evidence and no remote signal")
        return self


class PromptRecordV1(ContractModel):
    """Per-step side file: the exact prompts and schema sent, so a decision can be replayed or re-scored."""

    model_config = ConfigDict(**{**ContractModel.model_config, "str_strip_whitespace": False})

    schema_version: str = "supervisor_prompt_record.v1"
    run_id: str = Field(min_length=1)
    step: int = Field(ge=1)
    prompt_template_id: str = Field(min_length=1)
    prompt_template_version: str = Field(min_length=1)
    prompt_template_sha256: str = Field(pattern=SHA256_PATTERN)
    system_prompt: str = Field(min_length=1)
    user_prompt: str = Field(min_length=1)
    json_schema: dict[str, Any]
    prompt_sha256: str = Field(pattern=SHA256_PATTERN)
    context_sha256: str = Field(pattern=SHA256_PATTERN)
    json_schema_sha256: str = Field(pattern=SHA256_PATTERN)
