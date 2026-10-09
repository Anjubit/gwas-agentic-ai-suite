"""Opt-in live check: the Supervisor over fixture tools with a real local Ollama model.

Requires GWAS_AGENTIC_RUN_LIVE_LLM=1 and a running local Ollama daemon. The model defaults to qwen3.5:latest pinned to
the digest below; override both with GWAS_AGENTIC_LIVE_LLM_MODEL and GWAS_AGENTIC_LIVE_LLM_DIGEST. Skips (never
passes) when the daemon or model is unavailable, or when the model classifies CLOUD. Set
GWAS_AGENTIC_LIVE_LLM_SUMMARY to a file path to write the measured summary as JSON.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path

import pytest

from gwas_agentic_ai.contracts.llm import ProviderConfigV1
from gwas_agentic_ai.contracts.supervisor import EndpointClassification
from gwas_agentic_ai.llm.ollama import OllamaProvider, ProviderConfigurationError
from gwas_agentic_ai.supervisor.decision_log import verify_decision_log
from tests.supervisor_helpers import start

LIVE_MODEL = "qwen3.5:latest"
LIVE_DIGEST = "6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7"
PS = "/bin/ps"


class OllamaMemorySampler:
    """Peak summed RSS of processes whose command names Ollama (daemon and model runner), sampled with `ps`."""

    def __init__(self, interval: float = 0.25) -> None:
        self.interval, self.peak_rss_bytes, self.samples = interval, 0, 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _sample(self) -> int:
        completed = subprocess.run([PS, "-axo", "rss=,command="], capture_output=True, text=True, timeout=5,
                                   check=False)
        total = 0
        for line in completed.stdout.splitlines():
            rss, _, command = line.strip().partition(" ")
            if "ollama" in command.lower() and rss.isdigit():
                total += int(rss) * 1024
        return total

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.peak_rss_bytes = max(self.peak_rss_bytes, self._sample())
                self.samples += 1
            except (OSError, subprocess.TimeoutExpired):
                pass
            self._stop.wait(self.interval)

    def __enter__(self) -> "OllamaMemorySampler":
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._thread.join(timeout=10)


@pytest.mark.scientific_external
@pytest.mark.skipif(not os.environ.get("GWAS_AGENTIC_RUN_LIVE_LLM"),
                    reason="live local-model run requires explicit opt-in (GWAS_AGENTIC_RUN_LIVE_LLM=1)")
def test_live_local_ollama_supervisor_run(tmp_path):
    model = os.environ.get("GWAS_AGENTIC_LIVE_LLM_MODEL", LIVE_MODEL)
    digest = os.environ.get("GWAS_AGENTIC_LIVE_LLM_DIGEST", LIVE_DIGEST if model == LIVE_MODEL else "")
    if not digest:
        pytest.skip("GWAS_AGENTIC_LIVE_LLM_DIGEST is required for a non-default model")
    config = ProviderConfigV1.model_validate({"provider": "OLLAMA", "model": model, "expected_digest": digest})
    try:
        provider = OllamaProvider.connect(config)
    except ProviderConfigurationError as exc:
        pytest.skip(f"Ollama or model unavailable: {exc}")
    if provider.endpoint != EndpointClassification.LOCAL:
        pytest.skip(f"{model} classifies {provider.endpoint.value}; this live test only runs local models")

    started = time.monotonic()
    with OllamaMemorySampler() as sampler:
        supervisor = start(tmp_path, provider)
        result = supervisor.run()
    wall_s = time.monotonic() - started

    directory = supervisor.supervisor_dir
    records = verify_decision_log(directory / "decisions.jsonl")
    if provider.post_run is None:  # a paused run is not finalised; verify identity explicitly
        provider.verify_identity()
    assert provider.post_run is not None and provider.post_run.digest == digest
    attempts = [a for r in records if r.provider_call for a in r.provider_call.attempts]
    assert attempts, "the run made no model call"
    for attempt in attempts:
        meta = attempt.provider_metadata
        assert meta["thinking_chars"] == 0
        assert meta["requested.num_ctx"] == meta["effective.num_ctx"] == 4096
        assert meta["think_requested"] is False and meta["digest"] == digest
        if "observed.context_length" in meta:
            assert meta["observed.context_length"] == 4096
    if result.terminal_reason is not None:
        assert (directory / "provider" / "provider_classification_post_run.json").exists()

    summary = {
        "model": model, "digest": digest, "classification": provider.endpoint.value,
        "server_version": provider.classification.server_version,
        "stage": result.stage.value, "terminal_reason": result.terminal_reason.value if result.terminal_reason else None,
        "pending_review": result.pending_review.summary if result.pending_review else None,
        "decisions": [
            {"step": r.step, "kind": r.decision_kind.value,
             "action": r.action.action.value if r.action else None,
             "verdict": r.guardrail.verdict.value if r.guardrail else None,
             "rule": r.guardrail.rule_id if r.guardrail else None,
             "attempts": [
                 {"error": a.error.value, "done_reason": a.provider_metadata.get("done_reason"),
                  "load_ms": a.provider_metadata.get("load_ms"),
                  "prompt_eval_ms": a.provider_metadata.get("prompt_eval_ms"),
                  "generation_ms": a.provider_metadata.get("generation_ms"),
                  "total_ms": a.provider_metadata.get("total_ms"),
                  "input_tokens": a.input_tokens, "output_tokens": a.output_tokens,
                  "thinking_chars": a.provider_metadata.get("thinking_chars"),
                  "observed_size": a.provider_metadata.get("observed.size"),
                  "observed_size_vram": a.provider_metadata.get("observed.size_vram"),
                  "observed_context_length": a.provider_metadata.get("observed.context_length")}
                 for a in (r.provider_call.attempts if r.provider_call else [])]}
            for r in records],
        "wall_seconds": round(wall_s, 2),
        "peak_ollama_rss_bytes": sampler.peak_rss_bytes, "memory_samples": sampler.samples,
    }
    target = os.environ.get("GWAS_AGENTIC_LIVE_LLM_SUMMARY")
    if target:
        Path(target).write_text(json.dumps(summary, indent=2), encoding="utf-8")
