"""scripts/run_agent.py: argument rules, named refusals, benchmark-policy scope, and a mocked-provider REAL run."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

import run_agent  # noqa: E402

from gwas_agentic_ai.llm.scripted import CONTEXT_PREFIX  # noqa: E402
from gwas_agentic_ai.supervisor import load_policy  # noqa: E402
from gwas_agentic_ai.supervisor.decision_log import verify_decision_log  # noqa: E402

BENCHMARK_POLICY = REPO / "scripts" / "benchmark" / "supervisor_policy_benchmark_bhvr.yaml"
HOWARD_CONFIG = REPO / "configs" / "run_configs" / "howard2019" / "howard2019_10k.yaml"
DIGEST = "d" * 64


@pytest.mark.parametrize("argv,message", [
    (["c.yaml", "--provider", "ollama", "--run-id", "r", "--results", "x"], "requires --model"),
    (["c.yaml", "--provider", "baseline", "--model", "m", "--run-id", "r", "--results", "x"], "only valid with"),
    (["c.yaml", "--provider", "baseline", "--run-id", "r", "--results", "x", "--allow-cloud"], "together"),
    (["c.yaml", "--provider", "baseline", "--run-id", "r", "--results", "x", "--approval-ref", "a"], "together"),
])
def test_argument_rules(argv, message, capsys):
    with pytest.raises(SystemExit):
        run_agent.parse_args(argv)
    assert message in capsys.readouterr().err


def _fake_env(tmp_path, monkeypatch):
    for name in run_agent.REQUIRED_ENV:
        path = tmp_path / name.lower()
        path.mkdir()
        monkeypatch.setenv(name, str(path))


def test_refuses_and_names_a_missing_environment_variable(tmp_path, monkeypatch, capsys):
    _fake_env(tmp_path, monkeypatch)
    monkeypatch.delenv("GWAS_PLINK")
    code = run_agent.main([str(HOWARD_CONFIG), "--provider", "baseline", "--run-id", "r", "--results", str(tmp_path / "res")])
    assert code == 2 and "GWAS_PLINK" in capsys.readouterr().err
    assert not (tmp_path / "res").exists()  # nothing started


def test_refuses_and_names_a_missing_build_reference(tmp_path, monkeypatch, capsys):
    _fake_env(tmp_path, monkeypatch)
    summary = tmp_path / "summary.tsv"
    summary.write_text("SNP\tCHR\tBP\nrs1\t1\t100\n", encoding="utf-8")
    for name in ("mapping.yaml", "study.yaml", "qc.yaml", "bundle.yaml"):
        (tmp_path / name).write_text("x: 1\n", encoding="utf-8")
    config = tmp_path / "run.yaml"
    config.write_text(f"schema_version: run_config.v1\nrun_id: t\nsummary_path: {summary}\nmapping_path: mapping.yaml\n"
                      "study_config_path: study.yaml\nqc_profile_path: qc.yaml\nreference_bundle_path: bundle.yaml\n")
    monkeypatch.setenv("GWAS_BUILD_REFERENCE_ROOT", str(tmp_path / "no-build-refs"))
    code = run_agent.main([str(config), "--provider", "baseline", "--run-id", "r", "--results", str(tmp_path / "res")])
    err = capsys.readouterr().err
    assert code == 2 and "REFUSED: build reference" in err and "no-build-refs" in err


def test_benchmark_policy_scope_is_build_harmonise_validate_report():
    production, benchmark = load_policy(run_agent.PRODUCTION_POLICY), load_policy(BENCHMARK_POLICY)
    assert [step.action.value for step in benchmark.pipeline] == [
        "RESOLVE_BUILD", "HARMONISE", "VALIDATE_HARMONISATION", "GENERATE_REPORT"]
    assert {a.value for a in production.allowed_actions} - {a.value for a in benchmark.allowed_actions} == {
        "RUN_POST_GWAS", "SEARCH_LITERATURE"}
    same = {k: v for k, v in production.model_dump().items() if k not in {"policy_id", "pipeline", "allowed_actions"}}
    assert same == {k: v for k, v in benchmark.model_dump().items() if k not in {"policy_id", "pipeline", "allowed_actions"}}


class MockOllama:
    """Mocked Ollama HTTP transport: a local GGUF model that proposes the next scientific action from the schema."""

    def __init__(self) -> None:
        self.chats = 0

    def __call__(self, method, path, body, timeout):
        if path == "/api/version":
            return {"version": "mock"}
        if path == "/api/tags":
            return {"models": [{"name": "mock:latest", "model": "mock:latest", "digest": DIGEST}]}
        if path == "/api/show":
            return {"details": {"format": "gguf"}, "tensors": [{"name": "t"}], "capabilities": ["completion"]}
        if path == "/api/ps":
            return {"models": []}
        if path == "/api/chat":
            self.chats += 1
            legal = body["format"]["properties"]["action"]["enum"]
            action = next((a for a in legal if a not in {"REQUEST_HUMAN_REVIEW", "STOP"}), "REQUEST_HUMAN_REVIEW")
            context = json.loads(body["messages"][1]["content"][len(CONTEXT_PREFIX):])
            proposal = {"action": action, "input_artifact_ids": context["action_inputs"].get(action, []),
                        "reason": "mocked provider"}
            return {"done": True, "done_reason": "stop", "message": {"role": "assistant", "content": json.dumps(proposal)},
                    "prompt_eval_count": 500, "eval_count": 40, "total_duration": 1}
        raise AssertionError(path)


@pytest.mark.scientific_external
def test_mocked_provider_real_tools_howard_benchmark_policy(tmp_path, capsys):
    if not all(os.environ.get(name) for name in (*run_agent.REQUIRED_ENV, "GWAS_BUILD_HOWARD_INPUT")):
        pytest.skip("REAL tools, references and the Howard input are not configured")
    transport = MockOllama()
    code = run_agent.main([str(HOWARD_CONFIG), "--provider", "ollama", "--model", "mock:latest", "--run-id", "mock-run",
                           "--results", str(tmp_path / "res"), "--policy", str(BENCHMARK_POLICY)],
                          transport=transport, digest=DIGEST)
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["status"] == "COMPLETED" and out["terminal_reason"] == "WORKFLOW_COMPLETE"
    assert out["policy"] == "phase3-bounded-supervisor-benchmark-bhvr@1.0.0" and out["endpoint"] == "LOCAL"
    for key in ("final_report", "final_report_json", "run_manifest", "decision_log"):
        assert Path(out[key]).is_file()
    actions = [r.action.action.value for r in verify_decision_log(Path(out["decision_log"])) if r.action]
    assert actions == ["RESOLVE_BUILD", "HARMONISE", "VALIDATE_HARMONISATION", "GENERATE_REPORT", "STOP"]
    assert transport.chats == 4  # STOP after the report is forced, not model-decided
    state = json.loads((Path(out["decision_log"]).parent / "state.json").read_text())
    assert state["execution_modes"] == {"schema_version": "tool_execution_modes.v1", "build_resolver": "REAL",
                                        "harmonisation": "REAL", "postgwas": "REAL", "evidence": "REAL"}


def test_postgwas_annotation_is_not_configured_unless_declared():
    args = run_agent.parse_args(["c.yaml", "--provider", "baseline", "--run-id", "r", "--results", "x"])
    assert args.postgwas_config is None
