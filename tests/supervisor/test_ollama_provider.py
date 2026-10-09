"""OllamaProvider with a mocked HTTP transport: classification, pinned identity, explicit options, typed errors.

No network. Model tags below are classification fixtures only; nothing in the provider defaults to a model.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import pytest

from gwas_agentic_ai.contracts.llm import (
    PromptRecordV1,
    ProviderClassificationV1,
    ProviderConfigV1,
    ProviderKind,
    SignalIndicates,
    SignalSource,
)
from gwas_agentic_ai.contracts.supervisor import EndpointClassification, ProviderErrorKind, TerminalReason
from gwas_agentic_ai.llm.ollama import (
    OllamaProvider,
    ProviderConfigurationError,
    ProviderIdentityError,
    TransportError,
    TransportTimeout,
    classify,
    parse_modelfile_parameters,
)
from gwas_agentic_ai.llm.provider import StructuredGenerationRequestV1
from gwas_agentic_ai.supervisor.decision_log import verify_decision_log
from gwas_agentic_ai.supervisor.errors import SupervisorIntegrityError
from gwas_agentic_ai.supervisor.hashing import file_sha256
from tests.supervisor_helpers import PIPELINE, policy, start

LOCAL_MODEL = "fixture-local:latest"
DIGEST = "a" * 64
OTHER_DIGEST = "b" * 64
PROBED = datetime(2026, 10, 1, 12, 0, tzinfo=UTC)
LOCAL_SHOW = {
    "details": {"format": "gguf", "family": "fixture"},
    "tensors": [{"name": "token_embd.weight", "type": "Q4_K", "shape": [1, 1]}],
    "parameters": 'temperature 1\ntop_k 20\ntop_p 0.95\npresence_penalty 1.5\nstop "<|im_end|>"\nstop "<|end|>"',
    "capabilities": ["completion", "tools", "thinking"],
}
REMOTE_TAGS = {"remote_model": "fixture", "remote_host": "https://ollama.com:443"}
# The three cloud tags available on the development machine, with the shape Ollama 0.18.3 returns for them:
# remote fields appear only in /api/tags; /api/show has an empty format and no tensors.
CLOUD_TAGS = ["gpt-oss:20b-cloud", "gemma4:31b-cloud", "kimi-k2.6:cloud"]
CLOUD_SHOW = {"details": {"format": ""}, "capabilities": ["completion", "tools"]}


def config(model: str = LOCAL_MODEL, **updates: Any) -> ProviderConfigV1:
    return ProviderConfigV1.model_validate({"provider": "OLLAMA", "model": model, "expected_digest": DIGEST, **updates})


def chat_response(content: Any = None, **updates: Any) -> dict[str, Any]:
    if content is None:
        content = {"action": "STOP", "input_artifact_ids": [], "reason": "fixture"}
    body = {
        "model": LOCAL_MODEL, "done": True, "done_reason": "stop",
        "message": {"role": "assistant", "content": content if isinstance(content, str) else json.dumps(content)},
        "total_duration": 2_500_000_000, "load_duration": 2_000_000_000,
        "prompt_eval_count": 900, "prompt_eval_duration": 300_000_000,
        "eval_count": 40, "eval_duration": 150_000_000,
    }
    body.update(updates)
    return body


class FakeOllama:
    """Scripted Ollama daemon. `chat` items are dicts (responses) or exceptions (raised); the last one repeats."""

    def __init__(self, *, model: str = LOCAL_MODEL, digest: str = DIGEST, tags_extra: dict | None = None,
                 show: dict | None = None, chat: list | None = None, version: str = "0.18.3") -> None:
        self.model, self.digest = model, digest
        self.tags_extra, self.show = tags_extra or {}, LOCAL_SHOW if show is None else show
        self.chat, self.version = list(chat or [chat_response()]), version
        self.calls: list[tuple[str, str, dict | None, float]] = []

    def post_run_digest(self, digest: str) -> None:
        self.digest = digest  # every later probe sees the new digest

    def chat_bodies(self) -> list[dict]:
        return [body for _, path, body, _ in self.calls if path == "/api/chat"]

    def __call__(self, method: str, path: str, body: dict | None, timeout: float) -> Any:
        self.calls.append((method, path, body, timeout))
        if path == "/api/version":
            return {"version": self.version}
        if path == "/api/tags":
            return {"models": [{"name": self.model, "model": self.model, "digest": self.digest, **self.tags_extra},
                               {"name": "unrelated:latest", "model": "unrelated:latest", "digest": "c" * 64}]}
        if path == "/api/show":
            return self.show
        if path == "/api/ps":
            return {"models": [{"name": self.model, "model": self.model, "digest": self.digest,
                                "size": 7_000_000_000, "size_vram": 7_000_000_000, "context_length": 4096}]}
        if path == "/api/chat":
            item = self.chat.pop(0) if len(self.chat) > 1 else self.chat[0]
            if isinstance(item, Exception):
                raise item
            return item
        raise AssertionError(f"unexpected path {path}")


def connect(fake: FakeOllama, model: str = LOCAL_MODEL, **updates: Any) -> OllamaProvider:
    return OllamaProvider.connect(config(model, **updates), transport=fake, now=lambda: PROBED)


def request(**updates: Any) -> StructuredGenerationRequestV1:
    payload = dict(
        run_id="run", step=1, attempt=0, prompt_template_id="supervisor", prompt_template_version="1.0.0",
        prompt_template_sha256="1" * 64, system_prompt="system", user_prompt="user", prompt_sha256="2" * 64,
        json_schema={"type": "object"}, parameters={"temperature": 0, "seed": 42, "max_output_tokens": 300},
        timeout_seconds=120,
    )
    payload.update(updates)
    return StructuredGenerationRequestV1(**payload)


# -- configuration ---------------------------------------------------------------------------------
def test_config_has_no_default_model_and_requires_a_pinned_digest():
    with pytest.raises(ValueError):
        ProviderConfigV1.model_validate({"provider": "OLLAMA", "expected_digest": DIGEST})
    with pytest.raises(ValueError):
        ProviderConfigV1.model_validate({"provider": "OLLAMA", "model": LOCAL_MODEL})
    with pytest.raises(ValueError):
        config(expected_digest="sha256:abc")


def test_config_defaults_are_the_approved_deterministic_options():
    options = config().options
    assert (options.temperature, options.seed, options.top_k, options.top_p) == (0.0, 42, 1, 1.0)
    assert (options.presence_penalty, options.num_predict, options.num_ctx) == (0.0, 300, 4096)
    assert config().think is False


def test_thinking_cannot_be_enabled_and_output_must_fit_the_context():
    with pytest.raises(ValueError):
        config(think=True)
    with pytest.raises(ValueError):
        config(options={"num_predict": 4096, "num_ctx": 4096})


def test_modelfile_parameters_are_parsed_as_scalars():
    parsed = parse_modelfile_parameters(LOCAL_SHOW["parameters"])
    assert parsed == {"temperature": 1, "top_k": 20, "top_p": 0.95, "presence_penalty": 1.5,
                      "stop": "<|im_end|>|<|end|>"}


# -- classification (pure, non-live) ---------------------------------------------------------------
def classify_fixture(model: str, *, tags_entry: dict | None = None, show: dict | None = None,
                     base_url: str = "http://127.0.0.1:11434") -> ProviderClassificationV1:
    return classify(model=model, base_url=base_url, tags_entry={"digest": DIGEST, **(tags_entry or {})},
                    show=LOCAL_SHOW if show is None else show, server_version="0.18.3", probed_at=PROBED)


def test_local_gguf_model_without_remote_signals_is_local():
    result = classify_fixture(LOCAL_MODEL)
    assert result.classification == EndpointClassification.LOCAL
    assert any(s.indicates == SignalIndicates.LOCAL for s in result.signals)
    assert result.model_default_parameters["temperature"] == 1


@pytest.mark.parametrize("model", CLOUD_TAGS)
def test_cloud_tags_with_remote_fields_only_in_api_tags_are_cloud(model):
    result = classify_fixture(model, tags_entry=REMOTE_TAGS, show=CLOUD_SHOW)
    assert result.classification == EndpointClassification.CLOUD
    cloud = {(s.source, s.field) for s in result.signals if s.indicates == SignalIndicates.CLOUD}
    assert {(SignalSource.TAG_SUFFIX, "name"), (SignalSource.API_TAGS, "remote_model"),
            (SignalSource.API_TAGS, "remote_host")} <= cloud
    assert (SignalSource.API_SHOW, "remote_model") not in cloud  # tags-only remote fields still classify CLOUD


@pytest.mark.parametrize("model", CLOUD_TAGS)
def test_cloud_tag_suffix_alone_is_cloud_even_with_local_looking_show(model):
    result = classify_fixture(model)
    assert result.classification == EndpointClassification.CLOUD
    assert "TAG_SUFFIX.name" in result.reason


def test_remote_fields_without_suffix_are_cloud():
    for source in ("tags", "show"):
        result = (classify_fixture("renamed:latest", tags_entry=REMOTE_TAGS) if source == "tags"
                  else classify_fixture("renamed:latest", show={**LOCAL_SHOW, **REMOTE_TAGS}))
        assert result.classification == EndpointClassification.CLOUD


def test_missing_local_weights_evidence_fails_closed_to_cloud():
    result = classify_fixture("renamed:latest", show=CLOUD_SHOW)
    assert result.classification == EndpointClassification.CLOUD
    assert "fail closed" in result.reason


def test_non_loopback_base_url_is_cloud():
    result = classify_fixture(LOCAL_MODEL, base_url="http://10.0.0.5:11434")
    assert result.classification == EndpointClassification.CLOUD
    assert "BASE_URL.host" in result.reason


def test_contract_rejects_local_with_a_remote_signal():
    cloud = classify_fixture("gpt-oss:20b-cloud", tags_entry=REMOTE_TAGS, show=CLOUD_SHOW)
    with pytest.raises(ValueError):
        ProviderClassificationV1.model_validate({**cloud.model_dump(mode="python"), "classification": "LOCAL"})


# -- connection and pinned identity ----------------------------------------------------------------
def test_connect_probes_before_any_model_call():
    fake = FakeOllama()
    provider = connect(fake)
    assert [path for _, path, _, _ in fake.calls] == ["/api/version", "/api/tags", "/api/show"]
    assert provider.endpoint == EndpointClassification.LOCAL and provider.name == "ollama"
    assert provider.classification.digest == DIGEST and provider.classification.server_version == "0.18.3"


def test_connect_rejects_a_digest_that_differs_from_the_pin():
    with pytest.raises(ProviderIdentityError):
        connect(FakeOllama(digest=OTHER_DIGEST))


def test_connect_rejects_an_unlisted_model():
    with pytest.raises(ProviderConfigurationError):
        connect(FakeOllama(model="other:latest"))


def test_connect_fails_closed_when_the_server_is_unreachable():
    def down(method, path, body, timeout):
        raise TransportError("connection refused")

    with pytest.raises(ProviderConfigurationError):
        OllamaProvider.connect(config(), transport=down)


def test_post_run_digest_change_is_an_identity_failure():
    fake = FakeOllama()
    provider = connect(fake)
    fake.post_run_digest(OTHER_DIGEST)
    with pytest.raises(ProviderIdentityError):
        provider.verify_identity()
    assert provider.post_run is not None and provider.post_run.digest == OTHER_DIGEST


# -- one structured call ---------------------------------------------------------------------------
def test_success_sends_every_option_explicitly_and_records_requested_and_effective():
    fake = FakeOllama()
    result = connect(fake).generate_structured(request())
    assert result.error == ProviderErrorKind.NONE and result.parsed_json["action"] == "STOP"
    (body,) = fake.chat_bodies()
    assert body["stream"] is False and body["think"] is False and body["format"] == {"type": "object"}
    assert body["options"] == {"temperature": 0.0, "seed": 42, "top_k": 1, "top_p": 1.0, "presence_penalty": 0.0,
                               "num_predict": 300, "num_ctx": 4096}
    meta = result.provider_metadata
    for key, value in body["options"].items():
        assert meta[f"requested.{key}"] == value and meta[f"effective.{key}"] == value
    assert meta["model_default.temperature"] == 1 and meta["model_default.presence_penalty"] == 1.5
    assert meta["think_requested"] is False and meta["thinking_chars"] == 0 and meta["thinking_sha256"] == ""
    assert meta["digest"] == DIGEST and meta["classification"] == "LOCAL"


def test_load_time_is_recorded_separately_from_generation_time():
    result = connect(FakeOllama()).generate_structured(request())
    meta = result.provider_metadata
    assert (meta["load_ms"], meta["prompt_eval_ms"], meta["generation_ms"], meta["total_ms"]) == (2000, 300, 150, 2500)
    assert result.input_tokens == 900 and result.output_tokens == 40
    assert meta["observed.context_length"] == 4096 and meta["observed.size_vram"] == 7_000_000_000


def test_thinking_output_is_measured_and_hashed():
    fake = FakeOllama(chat=[chat_response(message={"role": "assistant", "thinking": "hmm",
                                                  "content": '{"action": "STOP", "reason": "x"}'})])
    meta = connect(fake).generate_structured(request()).provider_metadata
    assert meta["thinking_chars"] == 3 and len(meta["thinking_sha256"]) == 64


@pytest.mark.parametrize("item,kind", [
    (TransportTimeout("timed out"), ProviderErrorKind.TIMEOUT),
    (TransportError("connection reset"), ProviderErrorKind.UNAVAILABLE),
    ({"error": "model runner crashed"}, ProviderErrorKind.UNAVAILABLE),
    (chat_response(""), ProviderErrorKind.EMPTY),
    (chat_response("{not json"), ProviderErrorKind.MALFORMED_JSON),
])
def test_transport_and_output_failures_map_to_typed_errors(item, kind):
    result = connect(FakeOllama(chat=[item])).generate_structured(request())
    assert result.error == kind and result.parsed_json is None


def test_output_cut_at_num_predict_is_malformed_not_repaired():
    fake = FakeOllama(chat=[chat_response('{"action": "ST', done_reason="length", eval_count=300)])
    result = connect(fake).generate_structured(request())
    assert result.error == ProviderErrorKind.MALFORMED_JSON and result.parsed_json is None
    assert result.provider_metadata["truncation"] == "output" and "done_reason=length" in result.error_message


def test_valid_json_cut_at_num_predict_still_fails_closed():
    fake = FakeOllama(chat=[chat_response(done_reason="length")])
    result = connect(fake).generate_structured(request())
    assert result.error == ProviderErrorKind.MALFORMED_JSON


def test_possible_prompt_truncation_fails_closed():
    fake = FakeOllama(chat=[chat_response(prompt_eval_count=3796)])  # 3796 + 300 >= 4096
    result = connect(fake).generate_structured(request())
    assert result.error == ProviderErrorKind.UNAVAILABLE and result.parsed_json is None
    assert result.provider_metadata["truncation"] == "prompt_possible"


def test_prompt_just_below_the_limit_is_accepted():
    fake = FakeOllama(chat=[chat_response(prompt_eval_count=3795)])
    assert connect(fake).generate_structured(request()).error == ProviderErrorKind.NONE


def test_policy_and_config_conflict_fails_closed_without_a_call():
    fake = FakeOllama()
    result = connect(fake).generate_structured(request(parameters={"temperature": 0.7, "seed": 42}))
    assert result.error == ProviderErrorKind.UNAVAILABLE and "temperature" in result.error_message
    assert fake.chat_bodies() == []


# -- through the Supervisor ------------------------------------------------------------------------
class PipelineOllama(FakeOllama):
    """Answers each /api/chat with the next pipeline action, copying input IDs from the bounded context."""

    def __init__(self, actions: list[str], **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.actions = list(actions)

    def __call__(self, method, path, body, timeout):
        if path != "/api/chat":
            return super().__call__(method, path, body, timeout)
        self.calls.append((method, path, body, timeout))
        from gwas_agentic_ai.llm.scripted import CONTEXT_PREFIX

        context = json.loads(body["messages"][1]["content"][len(CONTEXT_PREFIX):])
        action = self.actions.pop(0)
        proposal = {"action": action, "input_artifact_ids": context["action_inputs"].get(action, []),
                    "reason": f"fixture {action}"}
        return chat_response(proposal)


def test_supervisor_run_records_provider_identity_prompts_and_metadata(tmp_path):
    fake = PipelineOllama(PIPELINE)
    supervisor = start(tmp_path, connect(fake))
    result = supervisor.run()
    assert result.terminal_reason == TerminalReason.WORKFLOW_COMPLETE
    directory = supervisor.supervisor_dir
    for name in ("provider_config", "provider_classification", "provider_classification_post_run"):
        assert (directory / "provider" / f"{name}.json").exists()
    records = verify_decision_log(directory / "decisions.jsonl")
    calls = [r for r in records if r.provider_call]
    assert len(calls) == len(PIPELINE) == len(fake.chat_bodies())
    for record in calls:
        call = record.provider_call
        assert call.provider == "ollama" and call.model == LOCAL_MODEL and call.endpoint == EndpointClassification.LOCAL
        prompt_file = directory / "prompts" / f"step-{record.step:03d}.json"
        prompt = PromptRecordV1.model_validate_json(prompt_file.read_text())
        attempt = call.attempts[0]
        assert attempt.provider_metadata["prompt_record_sha256"] == file_sha256(prompt_file)
        assert attempt.prompt_sha256 == prompt.prompt_sha256 and call.json_schema_sha256 == prompt.json_schema_sha256
        assert attempt.provider_metadata["thinking_chars"] == 0 and attempt.provider_metadata["load_ms"] == 2000
    prompt_body = fake.chat_bodies()[0]["messages"]
    first = PromptRecordV1.model_validate_json((directory / "prompts" / "step-001.json").read_text())
    assert prompt_body == [{"role": "system", "content": first.system_prompt},
                           {"role": "user", "content": first.user_prompt}]


def test_schema_invalid_output_is_retried_then_routed_to_human_review(tmp_path):
    fake = FakeOllama(chat=[chat_response({"action": "DELETE_EVERYTHING", "reason": "x"})])
    result = start(tmp_path, connect(fake)).run()
    assert result.terminal_reason is None and result.pending_review is not None
    assert len(fake.chat_bodies()) == 3


def test_timeouts_on_every_attempt_stop_as_model_unavailable(tmp_path):
    fake = FakeOllama(chat=[TransportTimeout("timed out")])
    result = start(tmp_path, connect(fake)).run()
    assert result.terminal_reason == TerminalReason.MODEL_UNAVAILABLE
    assert len(fake.chat_bodies()) == 3


def test_post_run_digest_mismatch_finalises_as_integrity_failure(tmp_path):
    fake = PipelineOllama(PIPELINE)
    supervisor = start(tmp_path, connect(fake))
    fake.post_run_digest(OTHER_DIGEST)
    with pytest.raises(SupervisorIntegrityError):
        supervisor.run()
    manifest = json.loads((supervisor.supervisor_dir / "run_manifest.json").read_text())
    assert any("provider identity check failed" in error for error in manifest["errors"])
    post = json.loads((supervisor.supervisor_dir / "provider" / "provider_classification_post_run.json").read_text())
    assert post["digest"] == OTHER_DIGEST


@pytest.mark.parametrize("model", CLOUD_TAGS)
def test_cloud_model_is_stopped_by_g14_before_any_chat_call(tmp_path, model):
    fake = FakeOllama(model=model, tags_extra=REMOTE_TAGS, show=CLOUD_SHOW)
    provider = connect(fake, model)
    assert provider.endpoint == EndpointClassification.CLOUD
    result = start(tmp_path, provider).run()
    assert result.terminal_reason == TerminalReason.CLOUD_NOT_APPROVED
    assert fake.chat_bodies() == []


def test_approved_cloud_model_may_be_called(tmp_path):
    fake = PipelineOllama(PIPELINE, model=CLOUD_TAGS[0], tags_extra=REMOTE_TAGS, show=CLOUD_SHOW)
    approved = policy(allow_cloud=True, cloud_approval_reference="G14-approval-fixture")
    result = start(tmp_path, connect(fake, CLOUD_TAGS[0]), policy_obj=approved).run()
    assert result.terminal_reason == TerminalReason.WORKFLOW_COMPLETE
    assert len(fake.chat_bodies()) == len(PIPELINE)


def test_provider_kind_is_closed():
    assert [kind.value for kind in ProviderKind] == ["OLLAMA"]


def test_run_manifest_v2_records_ollama_version_and_placement(tmp_path):
    from gwas_agentic_ai.contracts.provenance import RunManifestV2, parse_run_manifest

    supervisor = start(tmp_path, connect(PipelineOllama(PIPELINE)))
    supervisor.run()
    manifest = parse_run_manifest((supervisor.supervisor_dir / "run_manifest.json").read_text())
    assert isinstance(manifest, RunManifestV2)
    assert manifest.machine.ollama_server_version == "0.18.3"
    (placement,) = manifest.machine.ollama_placement
    assert placement.name == LOCAL_MODEL and placement.context_length == 4096 and placement.size_vram_bytes == 7_000_000_000


def test_cloud_style_response_without_stage_durations_records_them_as_not_reported():
    cloud_like = chat_response()
    for key in ("load_duration", "prompt_eval_duration", "eval_duration"):
        del cloud_like[key]
    cloud_like["total_duration"] = 2_122_109_417
    meta = connect(FakeOllama(chat=[cloud_like])).generate_structured(request()).provider_metadata
    assert (meta["load_ms"], meta["prompt_eval_ms"], meta["generation_ms"]) == (None, None, None)
    assert meta["total_ms"] == pytest.approx(2122.109417)


def test_a_reported_zero_duration_stays_zero():
    meta = connect(FakeOllama(chat=[chat_response(load_duration=0)])).generate_structured(request()).provider_metadata
    assert meta["load_ms"] == 0 and meta["generation_ms"] == 150


def test_non_numeric_duration_fails_closed_in_the_supervisor(tmp_path):
    fake = FakeOllama(chat=[chat_response(eval_duration="fast")])
    result = start(tmp_path, connect(fake)).run()
    assert result.terminal_reason == TerminalReason.MODEL_UNAVAILABLE
