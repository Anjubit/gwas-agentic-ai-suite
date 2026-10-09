"""Deterministic baseline: same context, schema, guardrails and provenance as a model; no AI decisions."""

from __future__ import annotations

from gwas_agentic_ai.contracts.supervisor import ReviewGate, TerminalReason, WorkflowStage
from gwas_agentic_ai.llm.scripted import DeterministicBaselineProvider
from tests.supervisor_helpers import (
    PIPELINE,
    ActionScript,
    FakeBuildResolver,
    actions_taken,
    happy_script,
    start,
    tools,
)


def test_baseline_completes_the_governed_workflow(tmp_path):
    supervisor = start(tmp_path, DeterministicBaselineProvider())
    result = supervisor.run()
    assert result.terminal_reason == TerminalReason.WORKFLOW_COMPLETE
    assert actions_taken(supervisor) == [*PIPELINE, "STOP"]
    assert supervisor.state.counters.invalid_provider_outputs == 0


def test_baseline_and_scripted_supervisor_take_the_same_path_on_the_same_task(tmp_path):
    baseline = start(tmp_path / "a", DeterministicBaselineProvider())
    scripted = start(tmp_path / "b", ActionScript(happy_script()))
    baseline.run(), scripted.run()
    assert actions_taken(baseline) == actions_taken(scripted)
    assert [r.gate for r in baseline.state.stage_results] == [r.gate for r in scripted.state.stage_results]


def test_baseline_requests_review_at_an_open_scientific_gate(tmp_path):
    supervisor = start(tmp_path, DeterministicBaselineProvider(),
                       tool_set=tools(tmp_path, build=FakeBuildResolver(["AMBIGUOUS"])))
    result = supervisor.run()
    assert result.paused and supervisor.state.pending_review.gate == ReviewGate.BUILD_GATE


def test_scientific_stop_gate_is_deterministic_for_any_provider(tmp_path):
    supervisor = start(tmp_path, DeterministicBaselineProvider(),
                       tool_set=tools(tmp_path, build=FakeBuildResolver(["UNSUPPORTED"])))
    result = supervisor.run()
    assert result.terminal_reason == TerminalReason.SCIENTIFIC_GATE_STOP
    assert result.stage == WorkflowStage.STOPPED_BY_POLICY
