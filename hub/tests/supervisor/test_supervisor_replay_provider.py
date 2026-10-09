from __future__ import annotations

from gwas_agentic_ai.contracts.supervisor import ProviderErrorKind, WorkflowStage
from gwas_agentic_ai.llm.scripted import ReplayProvider
from gwas_agentic_ai.supervisor.decision_log import read_records
from tests.supervisor_helpers import ActionScript, actions_taken, happy_script, start


def _recorded_run(tmp_path):
    supervisor = start(tmp_path, ActionScript(["{bad", *happy_script()]), store_root=tmp_path / "original")
    supervisor.run()
    return supervisor


def test_replay_reproduces_the_recorded_decisions_with_identical_prompts(tmp_path):
    original = _recorded_run(tmp_path)
    log = original.supervisor_dir / "decisions.jsonl"
    replay = ReplayProvider.from_log(log)
    replayed = start(tmp_path, replay, store_root=tmp_path / "replayed")
    assert replayed.run().stage == WorkflowStage.COMPLETED
    assert actions_taken(replayed) == actions_taken(original)
    first = [r.decision_kind for r in read_records(log)]
    second = [r.decision_kind for r in read_records(replayed.supervisor_dir / "decisions.jsonl")]
    assert first == second
    attempts = [a for r in read_records(replayed.supervisor_dir / "decisions.jsonl") if r.provider_call
                for a in r.provider_call.attempts]
    assert ProviderErrorKind.REPLAY_DIVERGENCE not in {a.error for a in attempts}
    assert [a.prompt_sha256 for a in attempts] == [
        a.prompt_sha256 for r in read_records(log) if r.provider_call for a in r.provider_call.attempts
    ]


def test_strict_replay_detects_a_different_context(tmp_path):
    original = _recorded_run(tmp_path)
    replay = ReplayProvider.from_log(original.supervisor_dir / "decisions.jsonl")
    diverged = start(tmp_path, replay, store_root=tmp_path / "other", run_id="another-run")
    result = diverged.run()
    attempts = read_records(diverged.supervisor_dir / "decisions.jsonl")[0].provider_call.attempts
    assert {a.error for a in attempts} == {ProviderErrorKind.REPLAY_DIVERGENCE}
    assert result.paused and diverged.state.actions == []
