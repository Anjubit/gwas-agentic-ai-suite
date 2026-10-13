# ----------------------------------------------------------------------------
# What:    Run the B1 Supervisor decision benchmark over the frozen checkpoints.
# Inputs:  --provider (repeatable), --repeats, optional --cloud-approval/--out/--num-predict/--condition; APPROVED gold labels
# Outputs: run directory under results/benchmark/ (rows.jsonl, manifest.json, per-call decision logs)
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""Run the B1 decision benchmark (requires APPROVED gold labels). Outputs go under results/benchmark/ (gitignored).

Usage:
  .venv/bin/python scripts/benchmark/run_b1.py --repeats 3 \
      --provider baseline --provider ollama:qwen3:4b --provider ollama:qwen3.5:latest --provider ollama:gemma3:4b \
      --provider ollama:gpt-oss:20b-cloud --provider ollama:gemma4:31b-cloud --cloud-approval thesis-bench-2026-10

Per provider: unload every loaded Ollama model (one model resident at a time), pin the model digest from
/api/tags, run one warm-up decision (recorded separately, excluded from scoring), then every case x repeats in
a fixed order. Each call records the harness row plus peak Ollama RSS and system swap during the call, and one
BenchmarkResultV1. A CLOUD-classified model runs only with --cloud-approval (recorded as the G14 approval
reference in the policy); otherwise G14 stops it before any call. Scoring is done offline (score_b1.py).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import harness as h  # noqa: E402  (puts the repository root on sys.path)

from gwas_agentic_ai.contracts.base import ProvenanceLinkV1, ToolIdentityV1  # noqa: E402
from gwas_agentic_ai.contracts.benchmark import (  # noqa: E402
    BenchmarkControlsV1,
    BenchmarkMetricV1,
    BenchmarkResultV1,
    BenchmarkSuite,
    MetricDirection,
)
from gwas_agentic_ai.contracts.llm import ProviderConfigV1  # noqa: E402
from gwas_agentic_ai.contracts.provenance import MachineEnvironmentV1, MachineEnvironmentV2, ModelIdentityV1  # noqa: E402
from gwas_agentic_ai.llm.ollama import OllamaProvider  # noqa: E402
from gwas_agentic_ai.llm.scripted import DeterministicBaselineProvider  # noqa: E402
from gwas_agentic_ai.provenance.machine import collect_machine_environment  # noqa: E402
from gwas_agentic_ai.supervisor.artifacts import artifact_ref, write_contract  # noqa: E402
from tests.supervisor_helpers import POLICY_PATH, policy  # noqa: E402

OLLAMA = "http://127.0.0.1:11434"
PS, SYSCTL, GIT = "/bin/ps", "/usr/sbin/sysctl", "/usr/bin/git"
HTTP_TIMEOUT = 30


def _http(method: str, path: str, body: dict | None = None) -> Any:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(OLLAMA + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
        return json.loads(response.read().decode() or "{}")


def unload_all() -> list[str]:
    """Unload every resident model (keep_alive 0) so exactly one model is loaded per provider block."""
    names = [item["name"] for item in _http("GET", "/api/ps").get("models", [])]
    for name in names:
        _http("POST", "/api/generate", {"model": name, "keep_alive": 0})
    deadline = time.monotonic() + 60
    while _http("GET", "/api/ps").get("models") and time.monotonic() < deadline:
        time.sleep(0.5)
    return names


def tag_digest(model: str) -> str:
    entries = [m for m in _http("GET", "/api/tags").get("models", []) if model in (m.get("name"), m.get("model"))]
    if len(entries) != 1:
        raise SystemExit(f"model {model!r} is not uniquely listed by /api/tags")
    return entries[0]["digest"]


def _swap_used_bytes() -> int | None:
    try:
        out = subprocess.run([SYSCTL, "-n", "vm.swapusage"], capture_output=True, text=True, timeout=5, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(r"used = ([\d.]+)([KMG])", out)
    if not match:
        return None
    return int(float(match.group(1)) * {"K": 1 << 10, "M": 1 << 20, "G": 1 << 30}[match.group(2)])


def _ollama_rss_bytes() -> int | None:
    try:
        out = subprocess.run([PS, "-axo", "rss=,command="], capture_output=True, text=True, timeout=5, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    total = 0
    for line in out.splitlines():
        rss, _, command = line.strip().partition(" ")
        if "ollama" in command.lower() and rss.isdigit():
            total += int(rss) * 1024
    return total


class Sampler:
    """Peak Ollama RSS and peak system swap used, sampled every 0.25 s during one call."""

    def __init__(self) -> None:
        self.peak_rss = self.peak_swap = None
        self.swap_before = _swap_used_bytes()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            rss, swap = _ollama_rss_bytes(), _swap_used_bytes()
            if rss is not None:
                self.peak_rss = max(self.peak_rss or 0, rss)
            if swap is not None:
                self.peak_swap = max(self.peak_swap or 0, swap)
            self._stop.wait(0.25)

    def __enter__(self) -> "Sampler":
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._thread.join(timeout=10)
        self.swap_after = _swap_used_bytes()


def _policy(*, num_predict: int | None, **updates: Any):
    """The committed policy, optionally with a different output-token limit (a labelled secondary condition)."""
    if num_predict is not None:
        updates["provider_parameters"] = {**policy().provider_parameters, "max_output_tokens": num_predict}
    return policy(**updates)


def make_provider(spec: str, *, cloud_approval: str | None, num_predict: int | None = None):
    """Return (provider, policy, provider_config_record) for 'baseline' or 'ollama:<model>'.

    `num_predict` (secondary conditions only) sets both the provider's num_predict and the policy's
    max_output_tokens, which must agree (the provider fails closed on a conflict).
    """
    if spec == "baseline":
        return DeterministicBaselineProvider(), _policy(num_predict=num_predict), None
    if not spec.startswith("ollama:"):
        raise SystemExit(f"unknown provider spec {spec!r}")
    model = spec.split(":", 1)[1]
    payload: dict[str, Any] = {"provider": "OLLAMA", "model": model, "expected_digest": tag_digest(model)}
    if num_predict is not None:
        payload["options"] = {"num_predict": num_predict}
    config = ProviderConfigV1.model_validate(payload)
    provider = OllamaProvider.connect(config)
    cloud = {"allow_cloud": True, "cloud_approval_reference": cloud_approval} \
        if provider.endpoint.value == "CLOUD" and cloud_approval else {}
    return provider, _policy(num_predict=num_predict, **cloud), config


def machine_v1(machine: MachineEnvironmentV2) -> MachineEnvironmentV1:
    """MachineEnvironmentV1 required by BenchmarkControlsV1, filled from V2 (chip and OS product version)."""
    return MachineEnvironmentV1(
        machine_id=machine.machine_id_sha256[:16], execution_backend=machine.execution_backend,
        operating_system=machine.os_name, os_version=machine.os_version, cpu_model=machine.chip or machine.cpu_architecture,
        cpu_count=machine.cpu_cores_logical or 1, ram_bytes=machine.ram_bytes or 1, python_version=machine.python_version,
    )


def _hub_dirty() -> list[str]:
    """Uncommitted tracked/untracked paths in the hub (recorded so a run can be tied to exact code)."""
    try:
        out = subprocess.run([GIT, "-C", str(h.REPO), "status", "--porcelain", "--untracked-files=normal"],
                             capture_output=True, text=True, timeout=10, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ["unknown"]
    return sorted(line[3:] for line in out.splitlines() if line.strip())


def _hub_commit() -> str:
    try:
        return subprocess.run([GIT, "-C", str(h.REPO), "rev-parse", "HEAD"], capture_output=True, text=True,
                              timeout=10, check=False).stdout.strip() or "unknown"
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"


def run(providers: list[str], *, repeats: int, out: Path, cloud_approval: str | None,
        case_ids: list[str] | None = None, warmup: bool = True, num_predict: int | None = None,
        condition: str = "primary") -> Path:
    gold = h.load_gold()
    h.require_approved(gold)
    cases = [c for c in gold["cases"] if case_ids is None or c["case_id"] in case_ids]
    out.mkdir(parents=True, exist_ok=False)
    benchmark_run_id = out.name
    machine = collect_machine_environment()
    machine_ref = write_contract(machine, out / "machine_environment.v2.json",
                                 artifact_id=f"{benchmark_run_id}:machine", role="machine_environment_v2")
    gold_ref = artifact_ref(h.GOLD_PATH, artifact_id="b1-gold", role="truth_set")
    policy_ref = artifact_ref(POLICY_PATH, artifact_id="supervisor-policy", role="configuration")
    hub = ToolIdentityV1(name="gwas-agentic-ai/b1-harness", version="1", git_commit=_hub_commit())
    manifest: dict[str, Any] = {"benchmark_run_id": benchmark_run_id, "started_at": datetime.now(UTC).isoformat(),
                                "gold_sha256": gold_ref.sha256, "policy_sha256": policy_ref.sha256, "repeats": repeats,
                                "cases": [c["case_id"] for c in cases], "providers": [], "hub_commit": hub.git_commit,
                                "hub_uncommitted_paths": _hub_dirty(),
                                "machine_sha256": machine_ref.sha256, "cloud_approval_reference": cloud_approval,
                                "condition": condition, "num_predict_override": num_predict}
    columns: list[str] | None = None
    with (out / "rows.jsonl").open("w", encoding="utf-8") as jsonl, (out / "rows.csv").open("w", newline="", encoding="utf-8") as raw_csv:
        writer = None
        for spec in providers:
            unloaded = unload_all()
            provider, bench_policy, config = make_provider(spec, cloud_approval=cloud_approval, num_predict=num_predict)
            entry = {"spec": spec, "provider": provider.name, "model": provider.model, "endpoint": provider.endpoint.value,
                     "digest": config.expected_digest if config else None, "unloaded_before": unloaded,
                     "started_at": datetime.now(UTC).isoformat()}
            if config is not None:
                write_contract(config, out / "providers" / f"{spec.replace(':', '_')}.config.json",
                               artifact_id=f"{spec}:config", role="provider_config")
                write_contract(provider.classification, out / "providers" / f"{spec.replace(':', '_')}.classification.json",
                               artifact_id=f"{spec}:classification", role="provider_classification")
            plan = ([("warmup", 0, cases[0])] if warmup else []) + [
                ("measured", repeat, case) for repeat in range(1, repeats + 1) for case in cases]
            for phase, repeat, case in plan:
                workdir = out / "work" / spec.replace(":", "_") / f"{phase}-r{repeat}-{case['case_id']}"
                started = datetime.now(UTC)
                with Sampler() as sampler:
                    row = h.run_decision(case, provider, workdir, bench_policy, pinned_prompt_sha256=case["prompt_sha256"])
                finished = datetime.now(UTC)
                row.update(provider_spec=spec, phase=phase, repeat=repeat, started_at=started.isoformat(),
                           finished_at=finished.isoformat(), peak_ollama_rss_bytes=sampler.peak_rss,
                           swap_before_bytes=sampler.swap_before, swap_peak_bytes=sampler.peak_swap,
                           swap_after_bytes=sampler.swap_after)
                jsonl.write(json.dumps(row, sort_keys=True) + "\n")
                jsonl.flush()
                if writer is None:
                    columns = sorted(row)
                    writer = csv.DictWriter(raw_csv, fieldnames=columns)
                    writer.writeheader()
                writer.writerow({k: row.get(k) for k in columns})
                raw_csv.flush()
                if phase == "measured":
                    _benchmark_result(out, benchmark_run_id, row, case, provider, bench_policy, gold_ref, policy_ref,
                                      machine, machine_ref, hub, started, finished)
            post_identity = None
            if hasattr(provider, "verify_identity"):
                try:
                    provider.verify_identity()
                    post_identity = "verified"
                except Exception as exc:  # noqa: BLE001 - recorded, never hidden
                    post_identity = f"FAILED: {type(exc).__name__}: {exc}"
            entry.update(finished_at=datetime.now(UTC).isoformat(), post_run_identity=post_identity)
            manifest["providers"].append(entry)
            (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
        unload_all()
    manifest["finished_at"] = datetime.now(UTC).isoformat()
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    return out


def _metric(name: str, value: Any, unit: str | None = None) -> BenchmarkMetricV1 | None:
    if value is None:
        return None
    return BenchmarkMetricV1(metric_name=name, value=value, unit=unit, direction=MetricDirection.DESCRIPTIVE)


def _benchmark_result(out, run_id, row, case, provider, bench_policy, gold_ref, policy_ref, machine, machine_ref, hub,
                      started, finished) -> None:
    model = ModelIdentityV1(
        provider=provider.name, model=provider.model or provider.name, model_version=row.get("digest"),
        endpoint_classification=provider.endpoint.value, prompt_version="gwas-supervisor@1.0.0",
        parameters=dict(bench_policy.provider_parameters))
    metrics = [m for m in (
        _metric("proposed_action", row["proposed_action"]), _metric("final_action", row["final_action"]),
        _metric("guardrail_verdict", row["guardrail_verdict"]), _metric("stage_after", row["stage_after"]),
        _metric("attempts", row["attempts"]), _metric("valid_first_try", row["valid_first_try"]),
        _metric("model_consulted", row["model_consulted"]), _metric("latency_ms", row["latency_ms"], "ms"),
        _metric("load_ms", row["load_ms"], "ms"), _metric("prompt_eval_ms", row["prompt_eval_ms"], "ms"),
        _metric("generation_ms", row["generation_ms"], "ms"), _metric("input_tokens", row["input_tokens"], "tokens"),
        _metric("output_tokens", row["output_tokens"], "tokens"),
        _metric("peak_ollama_rss_bytes", row["peak_ollama_rss_bytes"], "bytes"),
        _metric("swap_peak_bytes", row["swap_peak_bytes"], "bytes"),
    ) if m is not None]
    result = BenchmarkResultV1(
        benchmark_run_id=run_id, suite=BenchmarkSuite.AGENT, case_id=f"{case['case_id']}:r{row['repeat']}",
        started_at=started, finished_at=finished,
        controls=BenchmarkControlsV1(
            dataset=gold_ref, truth_set=gold_ref, prompt_version="gwas-supervisor@1.0.0", model=model,
            tool_versions=[hub], configuration=policy_ref, timeout_seconds=bench_policy.provider_timeout_seconds,
            retry_limit=bench_policy.max_llm_retries, allowed_actions=[a.value for a in bench_policy.allowed_actions],
            machine=machine_v1(machine), execution_backend="LOCAL", random_seed=bench_policy.provider_parameters.get("seed"),
        ),
        metrics=metrics, raw_results=[machine_ref],
        provenance=ProvenanceLinkV1(run_id=run_id, tool=hub, recorded_at=finished),
    )
    write_contract(result, out / "benchmark_results" / row["provider_spec"].replace(":", "_") /
                   f"{case['case_id']}-r{row['repeat']}.json",
                   artifact_id=f"{run_id}:{row['provider_spec']}:{case['case_id']}:r{row['repeat']}", role="benchmark_result")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--provider", action="append", required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--cloud-approval", default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--num-predict", type=int, default=None,
                        help="secondary condition only: output-token limit for provider and policy alike")
    parser.add_argument("--condition", default="primary", help="label recorded in the manifest")
    args = parser.parse_args()
    if args.num_predict is not None and args.condition == "primary":
        parser.error("--num-predict changes the protocol; give the secondary condition a --condition label")
    out = args.out or h.REPO / "results" / "benchmark" / f"b1-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}"
    print(run(args.provider, repeats=args.repeats, out=out, cloud_approval=args.cloud_approval,
              num_predict=args.num_predict, condition=args.condition))


if __name__ == "__main__":
    main()
