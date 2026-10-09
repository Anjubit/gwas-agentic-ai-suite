from __future__ import annotations

import json

import pytest

from gwas_agentic_ai.contracts.provenance import RunManifestV2, parse_run_manifest
from gwas_agentic_ai.contracts.supervisor import DecisionKind, SupervisorReportV1, SupervisorStateV1
from gwas_agentic_ai.provenance.run_store import RunStore
from gwas_agentic_ai.supervisor.decision_log import verify_decision_log
from gwas_agentic_ai.supervisor.errors import SupervisorIntegrityError
from gwas_agentic_ai.supervisor.hashing import file_sha256
from gwas_agentic_ai.supervisor.state import state_sha256
from tests.supervisor_helpers import ActionScript, happy_script, start


@pytest.fixture
def completed(tmp_path):
    supervisor = start(tmp_path, ActionScript(["{bad", *happy_script()]))
    supervisor.run()
    return supervisor


def test_every_step_has_a_complete_hash_chained_record(completed):
    records = verify_decision_log(completed.supervisor_dir / "decisions.jsonl", run_id="sup-run")
    assert len(records) == completed.state.step == 7
    for previous, current in zip(records, records[1:]):
        assert current.state_before_sha256 == previous.state_after_sha256
    assert records[-1].state_after_sha256 == state_sha256(completed.state)
    model_steps = [r for r in records if r.decision_kind == DecisionKind.PROVIDER_PROPOSAL]
    for record in model_steps:
        call = record.provider_call
        assert call.provider == "scripted" and call.model == "scripted-fixture"
        assert call.parameters and call.prompt_template_version == "1.0.0" and call.prompt_template_sha256
        assert all(a.prompt_sha256 and a.raw_response for a in call.attempts)
        assert record.available_actions and record.proposal and record.action and record.guardrail
        assert record.dispatched_tool and record.observation and record.counters is not None
        if record.action.action.value != "VALIDATE_HARMONISATION":  # validation produces a gate, not artifacts
            assert record.output_artifacts
    assert records[0].provider_call.attempts[0].raw_response == "{bad"


def test_forced_single_action_is_recorded_without_a_provider_call(completed):
    last = verify_decision_log(completed.supervisor_dir / "decisions.jsonl")[-1]
    assert last.decision_kind == DecisionKind.FORCED_SINGLE_ACTION
    assert last.provider_call is None and last.action.requested_by == "supervisor:deterministic-policy"
    assert last.available_actions == ["STOP"] and last.terminal_reason == "WORKFLOW_COMPLETE"


def test_state_snapshots_match_recorded_hashes(completed):
    records = verify_decision_log(completed.supervisor_dir / "decisions.jsonl")
    for record in records:
        snapshot = completed.supervisor_dir / "states" / f"state-{record.sequence:04d}.json"
        state = SupervisorStateV1.model_validate_json(snapshot.read_text())
        assert state_sha256(state) == record.state_after_sha256


@pytest.mark.parametrize("tamper", ["edit", "delete", "swap"])
def test_tampering_breaks_the_hash_chain(completed, tamper):
    path = completed.supervisor_dir / "decisions.jsonl"
    lines = path.read_text().splitlines()
    if tamper == "edit":
        assert '"HARMONISE"' in lines[1]
        lines[1] = lines[1].replace('"HARMONISE"', '"RUN_POST_GWAS"', 1)
    elif tamper == "delete":
        del lines[3]
    else:
        lines[1], lines[2] = lines[2], lines[1]
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(SupervisorIntegrityError):
        verify_decision_log(path)


def test_run_manifest_references_the_decision_log(completed):
    directory = completed.supervisor_dir
    manifest = parse_run_manifest((directory / "run_manifest.json").read_text())
    assert isinstance(manifest, RunManifestV2) and manifest.machine.schema_version == "machine_environment.v2"
    log = next(a for a in manifest.artifacts if a.role == "supervisor_decision_log")
    assert log.sha256 == file_sha256(directory / "decisions.jsonl")
    assert [a.action.value for a in manifest.actions][-1] == "STOP"
    assert manifest.models and manifest.models[0].model == "scripted-fixture"
    store_manifest = json.loads((completed._run.path / "manifest.json").read_text())
    assert store_manifest["provenance"]["decision_log"]["sha256"] == log.sha256
    assert RunStore(completed._run.path.parent).verify("sup-run") == []


def test_final_report_is_deterministic_and_states_limitations(completed):
    report = SupervisorReportV1.model_validate_json((completed.supervisor_dir / "final_report.json").read_text())
    assert report.termination_reason == "WORKFLOW_COMPLETE"
    assert any("not biological validation" in item for item in report.limitations)
    literature = report.literature_retrieval
    assert literature["retrieved"] and literature["interpretation"] == "not performed"
    assert "abstract" not in json.dumps(literature).lower()
    assert all("scripted choice" not in json.dumps(action) for action in report.actions)


def test_editing_the_final_record_is_detected_by_the_run_checksums(completed):
    path = completed.supervisor_dir / "decisions.jsonl"
    lines = path.read_text().splitlines()
    lines[-1] = lines[-1].replace('"WORKFLOW_COMPLETE"', '"AGENT_STOP"')
    path.write_text("\n".join(lines) + "\n")
    assert "supervisor/decisions.jsonl" in RunStore(completed._run.path.parent).verify("sup-run")
