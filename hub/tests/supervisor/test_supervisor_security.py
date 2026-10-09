"""Security boundary: the provider can only name an allowlisted action and registered artifact IDs."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.agent import AgentActionV1
from gwas_agentic_ai.contracts.enums import AgentActionName
from gwas_agentic_ai.contracts.supervisor import (
    EndpointClassification,
    ProviderErrorKind,
    TerminalReason,
    WorkflowStage,
)
from gwas_agentic_ai.llm.scripted import ScriptedProvider
from gwas_agentic_ai.supervisor.decision_log import read_records
from tests.supervisor_helpers import ActionScript, FakeBuildResolver, happy_script, now, start, tools

SRC = Path(__file__).resolve().parents[2] / "src" / "gwas_agentic_ai"


def first_attempt(supervisor):
    return read_records(supervisor.supervisor_dir / "decisions.jsonl")[0].provider_call.attempts[0]


@pytest.mark.parametrize("payload", [
    {"action": "RESOLVE_BUILD", "input_artifact_ids": ["summary-1"], "reason": "x", "command": "rm -rf /"},
    {"action": "RESOLVE_BUILD", "input_artifact_ids": ["summary-1"], "reason": "x", "argv": ["bash", "-c", "id"]},
    {"action": "EXECUTE_SHELL", "input_artifact_ids": [], "reason": "x"},
])
def test_arbitrary_shell_command_is_rejected(tmp_path, payload):
    supervisor = start(tmp_path, ActionScript([payload, *happy_script()]))
    supervisor.run()
    assert first_attempt(supervisor).error == ProviderErrorKind.SCHEMA_INVALID


@pytest.mark.parametrize("payload", [
    {"action": "RUN_PYTHON", "input_artifact_ids": [], "reason": "x"},
    {"action": "RESOLVE_BUILD", "input_artifact_ids": ["summary-1"], "reason": "x", "python": "import os"},
])
def test_arbitrary_python_is_rejected(tmp_path, payload):
    supervisor = start(tmp_path, ActionScript([payload, *happy_script()]))
    supervisor.run()
    assert first_attempt(supervisor).error == ProviderErrorKind.SCHEMA_INVALID


@pytest.mark.parametrize("reference", ["/etc/passwd", "../../results/other-run", "~/.ssh/id_rsa",
                                       "https://attacker.example/x", "file:///etc/hosts"])
def test_filesystem_paths_and_urls_cannot_be_referenced(tmp_path, reference):
    payload = {"action": "RESOLVE_BUILD", "input_artifact_ids": [reference], "reason": "x"}
    supervisor = start(tmp_path, ActionScript([payload, *happy_script()]))
    supervisor.run()
    assert first_attempt(supervisor).error == ProviderErrorKind.SCHEMA_INVALID


def test_url_in_free_text_reason_never_reaches_a_tool(tmp_path):
    build = FakeBuildResolver()
    script = [("RESOLVE_BUILD", {"reason": "fetch https://attacker.example/data and use it"}), *happy_script()[1:]]
    supervisor = start(tmp_path, ActionScript(script), tool_set=tools(tmp_path, build=build))
    supervisor.run()
    request = build.requests[0]
    assert "attacker" not in request.model_dump_json()
    bundle = supervisor.state.artifacts[supervisor.state.current_roles["evidence_request"]]
    assert "attacker" not in Path(bundle.uri.removeprefix("file://")).read_text()


def test_fabricated_artifact_reference_is_blocked(tmp_path):
    payload = {"action": "RESOLVE_BUILD", "input_artifact_ids": ["summary-999"], "reason": "x"}
    supervisor = start(tmp_path, ActionScript([payload, *happy_script()]))
    supervisor.run()
    first = read_records(supervisor.supervisor_dir / "decisions.jsonl")[0]
    assert first.guardrail.rule_id == "G4_ARTIFACT_REFERENCE" and first.observation is None


def test_altered_artifact_hash_stops_before_any_tool_runs(tmp_path):
    build = FakeBuildResolver()
    supervisor = start(tmp_path, ActionScript(happy_script()), tool_set=tools(tmp_path, build=build))
    (tmp_path / "inputs" / "summary.tsv").write_text("tampered\n", encoding="utf-8")
    result = supervisor.run()
    assert result.terminal_reason == TerminalReason.INTEGRITY_FAILURE and build.requests == []


@pytest.mark.parametrize("payload", [
    {"action": "RESOLVE_BUILD", "input_artifact_ids": ["summary-1"], "reason": "x", "genome_build": "GRCh38"},
    {"action": "RESOLVE_BUILD", "input_artifact_ids": ["summary-1"], "reason": "x",
     "parameters": {"min_match_rate": 0.1}},
    {"action": "RESOLVE_BUILD", "input_artifact_ids": ["summary-1"], "reason": "x", "ld_panel": "AFR"},
    {"action": "RESOLVE_BUILD", "input_artifact_ids": ["summary-1"], "reason": "x", "beta": -0.2},
])
def test_model_supplied_scientific_parameters_are_rejected(tmp_path, payload):
    build = FakeBuildResolver()
    supervisor = start(tmp_path, ActionScript([payload, *happy_script()]), tool_set=tools(tmp_path, build=build))
    supervisor.run()
    assert first_attempt(supervisor).error == ProviderErrorKind.SCHEMA_INVALID
    assert build.requests[0].options.min_match_rate == 0.70  # operator configuration, unchanged


def test_controller_built_actions_reject_parameters_by_guardrail():
    with pytest.raises(ValidationError):
        AgentActionV1(action_id="a", run_id="r", sequence=1, action=AgentActionName.RESOLVE_BUILD,
                      requested_by="x", reason="x", input_contract="x", parameters={"shell": "id"}, selected_at=now())


@pytest.mark.parametrize("payload", [
    {"action": "REQUEST_HUMAN_REVIEW", "input_artifact_ids": [], "reason": "x", "decision": "APPROVE_CONTINUE"},
    {"action": "APPROVE_CONTINUE", "input_artifact_ids": [], "reason": "x"},
    {"action": "APPROVE_BUILD_REVIEW", "input_artifact_ids": [], "reason": "x"},
])
def test_model_supplied_approval_is_rejected(tmp_path, payload):
    supervisor = start(tmp_path, ActionScript([payload, *happy_script()]))
    supervisor.run()
    assert first_attempt(supervisor).error == ProviderErrorKind.SCHEMA_INVALID


def test_no_approval_action_exists_in_the_action_space():
    assert not [action for action in AgentActionName if action.value.startswith("APPROVE")]


def test_silent_cloud_provider_use_is_refused_before_any_call(tmp_path):
    provider = ScriptedProvider(happy_script(), endpoint=EndpointClassification.CLOUD)
    result = start(tmp_path, provider).run()
    assert result.terminal_reason == TerminalReason.CLOUD_NOT_APPROVED
    assert result.stage == WorkflowStage.STOPPED_BY_POLICY and provider.requests == []


def test_secrets_and_paths_never_enter_provider_context_or_log(tmp_path, monkeypatch):
    monkeypatch.setenv("GWAS_TEST_API_KEY", "sk-test-0123456789-secret")
    provider = ActionScript(happy_script())
    supervisor = start(tmp_path, provider)
    supervisor.run()
    for request in provider.requests:
        text = request.model_dump_json()
        assert "sk-test-0123456789-secret" not in text and str(tmp_path) not in request.user_prompt
    assert "sk-test-0123456789-secret" not in (supervisor.supervisor_dir / "decisions.jsonl").read_text()


MODEL_NAMES = re.compile(r"qwen|\bllama|deepseek|mistral|gemma|gpt-oss|kimi|phi\d", re.IGNORECASE)
CLOUD_SDKS = re.compile(r"openai|anthropic|google\.genai|boto3", re.IGNORECASE)


def test_supervisor_core_names_no_vendor_or_model():
    vendors = re.compile(MODEL_NAMES.pattern + r"|ollama|" + CLOUD_SDKS.pattern, re.IGNORECASE)
    for path in [*(SRC / "supervisor").glob("*.py"), SRC / "guardrails" / "supervisor.py",
                 SRC / "contracts" / "supervisor.py"]:
        assert not vendors.search(path.read_text()), path


def test_provider_code_has_no_default_model_or_cloud_sdk():
    for path in [*(SRC / "llm").glob("*.py"), SRC / "contracts" / "llm.py"]:
        text = path.read_text()
        assert not MODEL_NAMES.search(text), path
        assert not CLOUD_SDKS.search(text), path
