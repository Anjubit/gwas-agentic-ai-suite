"""Ollama structured-output provider for the Supervisor (no default model).

* `OllamaProvider.connect(config)` probes `/api/version`, `/api/tags` and `/api/show` BEFORE any model call,
  classifies the model LOCAL/CLOUD fail-closed (tag suffix, remote fields in tags or show, local GGUF weights,
  base URL) and enforces the pinned digest. A CLOUD model is returned with endpoint CLOUD so guardrail G14
  stops the run before the first call unless cloud use is explicitly approved.
* Each attempt is exactly one `/api/chat` call (no internal retries, no output repair) with the JSON schema
  as `format`, `think: false`, and every decoding option sent explicitly.
* Failures map to typed errors: transport timeout -> TIMEOUT; unreachable/HTTP error or possible prompt
  truncation or a policy/config conflict -> UNAVAILABLE; output cut at `num_predict` (done_reason=length)
  -> MALFORMED_JSON; empty/invalid JSON -> EMPTY/MALFORMED_JSON. The Supervisor validates the proposal.
"""

from __future__ import annotations

import hashlib
import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from gwas_agentic_ai.contracts.llm import (
    ClassificationSignalV1,
    ProviderClassificationV1,
    ProviderConfigV1,
    ProviderKind,
    SignalIndicates,
    SignalSource,
)
from gwas_agentic_ai.contracts.supervisor import EndpointClassification, ProviderErrorKind

from .provider import StructuredGenerationRequestV1, StructuredGenerationResultV1, parse_structured_text

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
CLOUD_SUFFIXES = ("-cloud", ":cloud")
NS_PER_MS = 1_000_000
Transport = Callable[[str, str, "dict[str, Any] | None", float], Any]


class ProviderIdentityError(RuntimeError):
    """The model's digest or classification differs from the pinned/pre-run identity (integrity failure)."""


class ProviderConfigurationError(RuntimeError):
    """The configured model or server cannot be probed or is not available."""


class TransportTimeout(RuntimeError):
    pass


class TransportError(RuntimeError):
    pass


def urllib_transport(base_url: str) -> Transport:
    """Default HTTP transport (stdlib only). Raises TransportTimeout/TransportError, never returns partial data."""

    def call(method: str, path: str, body: dict[str, Any] | None, timeout: float) -> Any:
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(base_url.rstrip("/") + path, data=data, method=method,
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except (TimeoutError, socket.timeout) as exc:
            raise TransportTimeout(str(exc)) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise TransportTimeout(str(exc.reason)) from exc
            raise TransportError(f"{type(exc).__name__}: {exc}") from exc
        except (OSError, ValueError) as exc:
            raise TransportError(f"{type(exc).__name__}: {exc}") from exc

    return call


def _scalar(value: str) -> str | int | float | bool:
    for cast in (int, float):
        try:
            return cast(value)
        except ValueError:
            continue
    return value


def parse_modelfile_parameters(text: str | None) -> dict[str, str | int | float | bool]:
    """`/api/show` 'parameters' text ('name   value' per line) -> scalars; repeated keys (stop) are joined."""
    result: dict[str, str | int | float | bool] = {}
    for line in (text or "").splitlines():
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        key, value = parts[0], parts[1].strip().strip('"')
        result[key] = f"{result[key]}|{value}" if key in result else _scalar(value)
    return result


def classify(
    *, model: str, base_url: str, tags_entry: dict[str, Any], show: dict[str, Any], server_version: str,
    probed_at: datetime,
) -> ProviderClassificationV1:
    """Pure fail-closed classification: LOCAL only with local-weights evidence and no remote signal."""
    signals: list[ClassificationSignalV1] = []
    suffix = model.lower().endswith(CLOUD_SUFFIXES)
    signals.append(ClassificationSignalV1(source=SignalSource.TAG_SUFFIX, field="name", value=model,
                                          indicates=SignalIndicates.CLOUD if suffix else SignalIndicates.NONE))
    for source, payload in ((SignalSource.API_TAGS, tags_entry), (SignalSource.API_SHOW, show)):
        for field in ("remote_model", "remote_host"):
            value = payload.get(field)
            signals.append(ClassificationSignalV1(source=source, field=field, value=str(value or ""),
                                                  indicates=SignalIndicates.CLOUD if value else SignalIndicates.NONE))
    details = show.get("details") or {}
    weights_format = str(details.get("format") or "")
    tensors = show.get("tensors") or []
    local_weights = weights_format.lower() == "gguf" and bool(tensors)
    signals.append(ClassificationSignalV1(
        source=SignalSource.API_SHOW, field="details.format+tensors",
        value=f"format={weights_format or 'none'};tensors={len(tensors)}",
        indicates=SignalIndicates.LOCAL if local_weights else SignalIndicates.NONE))
    host = (urllib.parse.urlparse(base_url).hostname or "").lower()
    signals.append(ClassificationSignalV1(source=SignalSource.BASE_URL, field="host", value=host,
                                          indicates=SignalIndicates.NONE if host in LOOPBACK_HOSTS else SignalIndicates.CLOUD))
    cloud = [s for s in signals if s.indicates == SignalIndicates.CLOUD]
    if cloud:
        classification = EndpointClassification.CLOUD
        reason = "remote signal(s): " + ", ".join(f"{s.source.value}.{s.field}" for s in cloud)
    elif local_weights:
        classification = EndpointClassification.LOCAL
        reason = "local GGUF weights present and no remote signal"
    else:
        classification = EndpointClassification.CLOUD
        reason = "no positive evidence of local weights (fail closed)"
    digest = str(tags_entry.get("digest") or "")
    return ProviderClassificationV1(
        provider=ProviderKind.OLLAMA, model=model, classification=classification, reason=reason, signals=signals,
        digest=digest, server_version=server_version, base_url=base_url,
        model_default_parameters=parse_modelfile_parameters(show.get("parameters")),
        capabilities=[str(c) for c in show.get("capabilities") or []], probed_at=probed_at,
    )


def _duration_ms(response: dict[str, Any], key: str) -> float | None:
    """A reported duration (ns) in ms; None when the server does not report it (e.g. Ollama cloud), never 0."""
    value = response.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"non-numeric {key} in Ollama response: {value!r}")  # malformed: fails closed upstream
    return value / NS_PER_MS


class OllamaProvider:
    """LLMProvider for an Ollama daemon. Construct with `connect()`; the model must match its pinned digest."""

    def __init__(self, config: ProviderConfigV1, classification: ProviderClassificationV1, transport: Transport,
                 now: Callable[[], datetime]) -> None:
        self._config = config
        self._classification = classification
        self._transport = transport
        self._now = now
        self.post_run: ProviderClassificationV1 | None = None

    # -- construction / identity --------------------------------------------------------------
    @classmethod
    def probe(cls, config: ProviderConfigV1, transport: Transport, now: Callable[[], datetime]) -> ProviderClassificationV1:
        timeout = config.probe_timeout_seconds
        try:
            version = transport("GET", "/api/version", None, timeout)
            tags = transport("GET", "/api/tags", None, timeout)
            show = transport("POST", "/api/show", {"model": config.model}, timeout)
        except (TransportTimeout, TransportError) as exc:
            raise ProviderConfigurationError(f"cannot probe Ollama at {config.base_url}: {exc}") from exc
        entries = [m for m in (tags or {}).get("models", []) if config.model in (m.get("name"), m.get("model"))]
        if len(entries) != 1:
            raise ProviderConfigurationError(f"model {config.model!r} is not uniquely listed by /api/tags")
        if not isinstance(show, dict) or "error" in show:
            raise ProviderConfigurationError(f"/api/show failed for {config.model!r}")
        return classify(model=config.model, base_url=config.base_url, tags_entry=entries[0], show=show,
                        server_version=str((version or {}).get("version") or "unknown"), probed_at=now())

    @classmethod
    def connect(cls, config: ProviderConfigV1, *, transport: Transport | None = None,
                now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> "OllamaProvider":
        """Probe, classify and enforce the pinned digest before any model call."""
        transport = transport or urllib_transport(config.base_url)
        classification = cls.probe(config, transport, now)
        if classification.digest != config.expected_digest:
            raise ProviderIdentityError(
                f"model digest {classification.digest} differs from pinned {config.expected_digest}")
        return cls(config, classification, transport, now)

    def verify_identity(self) -> None:
        """Post-run check: same digest and same classification as before the run (else integrity failure)."""
        after = self.probe(self._config, self._transport, self._now)
        self.post_run = after
        if after.digest != self._config.expected_digest:
            raise ProviderIdentityError(f"post-run digest {after.digest} differs from pinned {self._config.expected_digest}")
        if after.classification != self._classification.classification:
            raise ProviderIdentityError("post-run endpoint classification differs from the pre-run classification")

    def provenance_records(self) -> dict[str, Any]:
        records: dict[str, Any] = {"provider_config": self._config, "provider_classification": self._classification}
        if self.post_run is not None:
            records["provider_classification_post_run"] = self.post_run
        return records

    def runtime_info(self) -> dict[str, Any]:
        """Server version and current model placement from /api/ps (best effort; never raises)."""
        try:
            ps = self._transport("GET", "/api/ps", None, self._config.probe_timeout_seconds)
        except (TransportTimeout, TransportError):
            ps = None
        placement = []
        for item in (ps or {}).get("models", []):
            placement.append({k: item.get(k) for k in ("name", "digest", "size", "size_vram", "context_length", "expires_at")
                              if k in item})
        return {"ollama_server_version": self._classification.server_version, "ollama_placement": placement}

    # -- LLMProvider ------------------------------------------------------------------------------
    @property
    def name(self) -> str:
        return "ollama"

    @property
    def model(self) -> str:
        return self._config.model

    @property
    def endpoint(self) -> EndpointClassification:
        return self._classification.classification

    @property
    def classification(self) -> ProviderClassificationV1:
        return self._classification

    def _metadata(self) -> dict[str, Any]:
        options = self._config.options.model_dump(exclude={"schema_version"})
        defaults = self._classification.model_default_parameters
        meta: dict[str, Any] = {
            "provider_kind": "OLLAMA", "model": self._config.model, "digest": self._classification.digest,
            "classification": self._classification.classification.value,
            "classification_reason": self._classification.reason,
            "server_version": self._classification.server_version, "think_requested": self._config.think,
        }
        for key, value in options.items():
            meta[f"requested.{key}"] = value
            meta[f"effective.{key}"] = value  # every option is sent explicitly, so it overrides the Modelfile
        for key, value in defaults.items():
            meta[f"model_default.{key}"] = value
        return meta

    def _observed(self) -> dict[str, Any]:
        """What the daemon reports for the loaded model after a call (best effort; absent values stay absent)."""
        try:
            ps = self._transport("GET", "/api/ps", None, self._config.probe_timeout_seconds)
        except (TransportTimeout, TransportError):
            return {"observed.available": False}
        for item in (ps or {}).get("models", []):
            if self._config.model in (item.get("name"), item.get("model")):
                observed: dict[str, Any] = {"observed.available": True}
                for key in ("context_length", "size", "size_vram"):
                    if isinstance(item.get(key), (int, float)):
                        observed[f"observed.{key}"] = item[key]
                return observed
        return {"observed.available": False}

    def _conflict(self, parameters: dict[str, Any]) -> str | None:
        options = self._config.options
        pairs = (("temperature", options.temperature), ("seed", options.seed), ("max_output_tokens", options.num_predict))
        conflicts = [f"{k}: policy={parameters[k]} config={v}" for k, v in pairs if k in parameters and parameters[k] != v]
        return "; ".join(conflicts) or None

    def generate_structured(self, request: StructuredGenerationRequestV1) -> StructuredGenerationResultV1:
        meta = self._metadata()
        conflict = self._conflict(request.parameters)
        if conflict:
            return StructuredGenerationResultV1(error=ProviderErrorKind.UNAVAILABLE, provider_metadata=meta,
                                                error_message=f"provider configuration conflicts with policy: {conflict}")
        body = {
            "model": self._config.model,
            "messages": [{"role": "system", "content": request.system_prompt},
                         {"role": "user", "content": request.user_prompt}],
            "stream": False, "format": request.json_schema, "think": self._config.think,
            "options": self._config.options.model_dump(exclude={"schema_version"}),
            "keep_alive": self._config.keep_alive,
        }
        started = time.monotonic()
        try:
            response = self._transport("POST", "/api/chat", body, request.timeout_seconds)
        except TransportTimeout as exc:
            return StructuredGenerationResultV1(error=ProviderErrorKind.TIMEOUT, provider_metadata=meta,
                                                error_message=f"timeout after {request.timeout_seconds:g} s: {exc}",
                                                latency_ms=(time.monotonic() - started) * 1000)
        except TransportError as exc:
            return StructuredGenerationResultV1(error=ProviderErrorKind.UNAVAILABLE, provider_metadata=meta,
                                                error_message=str(exc), latency_ms=(time.monotonic() - started) * 1000)
        latency = (time.monotonic() - started) * 1000
        if not isinstance(response, dict) or "error" in response:
            message = response.get("error") if isinstance(response, dict) else "non-object response"
            return StructuredGenerationResultV1(error=ProviderErrorKind.UNAVAILABLE, provider_metadata=meta,
                                                error_message=f"Ollama error: {message}", latency_ms=latency)
        message = response.get("message") or {}
        content = message.get("content")
        thinking = message.get("thinking") or ""
        prompt_tokens = response.get("prompt_eval_count")
        output_tokens = response.get("eval_count")
        done_reason = str(response.get("done_reason") or "")
        meta.update({
            "done_reason": done_reason,
            "thinking_chars": len(thinking),
            "thinking_sha256": hashlib.sha256(thinking.encode("utf-8")).hexdigest() if thinking else "",
            "load_ms": _duration_ms(response, "load_duration"),
            "prompt_eval_ms": _duration_ms(response, "prompt_eval_duration"),
            "generation_ms": _duration_ms(response, "eval_duration"),
            "total_ms": _duration_ms(response, "total_duration"),
            "prompt_eval_count": prompt_tokens, "eval_count": output_tokens,
            "truncation": "none",
        })
        meta.update(self._observed())
        counts = {"latency_ms": latency, "input_tokens": prompt_tokens, "output_tokens": output_tokens}
        num_ctx, num_predict = self._config.options.num_ctx, self._config.options.num_predict
        if isinstance(prompt_tokens, int) and prompt_tokens + num_predict >= num_ctx:
            meta["truncation"] = "prompt_possible"
            return StructuredGenerationResultV1(
                raw_text=content, error=ProviderErrorKind.UNAVAILABLE, provider_metadata=meta,
                error_message=f"possible prompt truncation: prompt_eval_count={prompt_tokens} + num_predict="
                              f"{num_predict} >= num_ctx={num_ctx}", **counts)
        if done_reason == "length":
            meta["truncation"] = "output"
            return StructuredGenerationResultV1(raw_text=content, error=ProviderErrorKind.MALFORMED_JSON,
                                                provider_metadata=meta, error_message="output truncated at num_predict "
                                                f"(done_reason=length, eval_count={output_tokens})", **counts)
        result = parse_structured_text(content, provider_metadata=meta, **counts)
        return result
