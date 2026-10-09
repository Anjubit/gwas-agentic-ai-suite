"""Fail closed on harmoniser QC gate verdicts that contradict, or cannot be checked against, their own numbers."""

from __future__ import annotations

import pytest

from gwas_agentic_ai.contracts.supervisor import ReviewGate, WorkflowStage
from gwas_agentic_ai.tools.harmonisation.validation import qc_gate_consistency
from tests.supervisor_helpers import (
    INCONSISTENT_DROP_GATE,
    UNCHECKABLE_DROP_GATE,
    ActionScript,
    FakeHarmoniser,
    actions_taken,
    happy_script,
    start,
    tools,
)

UP_TO_VALIDATION = [(a,) for a in ("RESOLVE_BUILD", "HARMONISE", "VALIDATE_HARMONISATION", "REQUEST_HUMAN_REVIEW")]


def drop(requires_review, fraction, limit=0.05, **extra):
    return {"requires_review": requires_review, "excluded_fraction": fraction, "max_excluded_fraction": limit, **extra}


@pytest.mark.parametrize("gate,status", [
    (drop(False, 0.0134), "CONSISTENT"),
    (drop(True, 0.33), "CONSISTENT"),
    (drop(False, 0.05), "CONSISTENT"),  # boundary: the harmoniser rule is strictly greater than the limit
    (drop(True, 0.05), "INCONSISTENT"),
    (drop(False, 0.33), "INCONSISTENT"),
    (drop(True, 0.02), "INCONSISTENT"),
    (drop(False, 0.0134, excluded_rows=134, total_rows=10000), "CONSISTENT"),
    (drop(False, 0.0134, excluded_rows=500, total_rows=10000), "INCONSISTENT"),
    (drop(False, None), "UNCHECKABLE"),
    (drop(False, True), "UNCHECKABLE"),
    ({"requires_review": False, "max_excluded_fraction": 0.05}, "UNCHECKABLE"),
])
def test_drop_gate_consistency(gate, status):
    assert qc_gate_consistency(gate, "drop_gate")["status"] == status


@pytest.mark.parametrize("gate,status", [
    ({"requires_review": False, "snv_reference_mismatch_fraction": 0.01, "max_fraction": 0.01}, "CONSISTENT"),
    ({"requires_review": True, "snv_reference_mismatch_fraction": 0.02, "max_fraction": 0.01}, "CONSISTENT"),
    ({"requires_review": False, "snv_reference_mismatch_fraction": 0.02, "max_fraction": 0.01}, "INCONSISTENT"),
    ({"requires_review": False, "max_fraction": 0.01}, "UNCHECKABLE"),
])
def test_reference_mismatch_gate_consistency(gate, status):
    assert qc_gate_consistency(gate, "reference_mismatch_gate")["status"] == status


def run_to_validation(tmp_path, **harmoniser):
    supervisor = start(tmp_path, ActionScript(UP_TO_VALIDATION),
                       tool_set=tools(tmp_path, harmoniser=FakeHarmoniser(**harmoniser)))
    result = supervisor.run()
    return supervisor, result


@pytest.mark.parametrize("override,rule", [
    ({"drop_gate": INCONSISTENT_DROP_GATE}, "QC_GATE_INCONSISTENT"),
    ({"drop_gate": UNCHECKABLE_DROP_GATE}, "QC_GATE_UNCHECKABLE"),
])
def test_unreliable_drop_gate_pauses_for_human_review(tmp_path, override, rule):
    supervisor, result = run_to_validation(tmp_path, qc_gates=override)
    assert result.stage == WorkflowStage.AWAITING_HUMAN_REVIEW
    gate = supervisor.state.open_gate
    assert gate.rule_id == rule and gate.gate_key == ReviewGate.HARMONISATION_DROP_GATE
    assert supervisor.state.pending_review.gate == ReviewGate.HARMONISATION_DROP_GATE


def test_unreliable_mismatch_gate_pauses_on_the_mismatch_gate(tmp_path):
    bad = {"requires_review": False, "snv_reference_mismatch_fraction": 0.02, "max_fraction": 0.01}
    supervisor, result = run_to_validation(tmp_path, qc_gates={"reference_mismatch_gate": bad})
    assert result.stage == WorkflowStage.AWAITING_HUMAN_REVIEW
    assert supervisor.state.open_gate.rule_id == "QC_GATE_INCONSISTENT"
    assert supervisor.state.open_gate.gate_key == ReviewGate.HARMONISATION_REFERENCE_MISMATCH_GATE


def test_inconsistency_outranks_a_truthful_review_verdict(tmp_path):
    supervisor, _ = run_to_validation(tmp_path, mismatch_review=True, qc_gates={"drop_gate": INCONSISTENT_DROP_GATE})
    assert supervisor.state.open_gate.rule_id == "QC_GATE_INCONSISTENT"


def test_consistent_gates_proceed(tmp_path):
    supervisor = start(tmp_path, ActionScript(happy_script()))
    result = supervisor.run()
    assert result.stage == WorkflowStage.COMPLETED
    validation = next(r for r in supervisor.state.stage_results if r.action.value == "VALIDATE_HARMONISATION")
    assert validation.rule_id == "H1_H2_VALIDATED"
    assert "VALIDATE_HARMONISATION" in actions_taken(supervisor)


def test_boundary_fraction_equal_to_limit_proceeds(tmp_path):
    boundary = drop(False, 0.05)
    supervisor = start(tmp_path, ActionScript(happy_script()),
                       tool_set=tools(tmp_path, harmoniser=FakeHarmoniser(qc_gates={"drop_gate": boundary})))
    assert supervisor.run().stage == WorkflowStage.COMPLETED


def test_consistent_review_verdict_still_uses_the_dl003_rule(tmp_path):
    supervisor, result = run_to_validation(tmp_path, drop_review=True)
    assert result.stage == WorkflowStage.AWAITING_HUMAN_REVIEW
    assert supervisor.state.open_gate.rule_id == "DL-003_DROP_GATE"
