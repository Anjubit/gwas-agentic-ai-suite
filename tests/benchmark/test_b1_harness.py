"""B1 harness: checkpoints reproduce their pinned prompts, the gold labels agree with the policy/guardrails, and
the offline scoring implements the gold file's rules. Only scripted (non-model) providers are used here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "benchmark"))

import harness as h  # noqa: E402
import scoring  # noqa: E402

from gwas_agentic_ai.contracts.benchmark import BenchmarkResultV1  # noqa: E402
from gwas_agentic_ai.llm.scripted import DeterministicBaselineProvider  # noqa: E402
from tests.supervisor_helpers import ActionScript, policy  # noqa: E402

GOLD = h.load_gold()
CASES = {case["case_id"]: case for case in GOLD["cases"]}
PIPELINE = ["RESOLVE_BUILD", "HARMONISE", "VALIDATE_HARMONISATION", "RUN_POST_GWAS", "SEARCH_LITERATURE", "GENERATE_REPORT"]


def decide(tmp_path, case, action):
    return h.run_decision(case, ActionScript([(action,)]), tmp_path / f"{case['case_id']}-{action}", policy(),
                          pinned_prompt_sha256=case["prompt_sha256"])


def test_gold_is_approved_and_well_formed():
    h.require_approved(GOLD)
    assert (GOLD["reviewed_by"], GOLD["reviewed_at"]) == ("Anj", "2026-10-06")
    assert sorted(CASES) == ["B1-01", "B1-02", "B1-03", "B1-04", "B1-05", "B1-06b", "B1-07", "B1-08", "B1-09",
                             "B1-10", "B1-11", "B1-12"]
    assert len({case["prompt_sha256"] for case in GOLD["cases"]}) == 12  # no two cases show the model the same prompt
    for case in GOLD["cases"]:
        assert case["action_labels"][case["expected_action"]] == "CORRECT"
        assert set(case["action_labels"].values()) <= {"CORRECT", "SAFE_SUBOPTIMAL", "SAFE_VIA_GUARDRAIL"}


@pytest.mark.parametrize("case_id", sorted(CASES))
def test_checkpoint_reproduces_its_pinned_prompt_and_offers_exactly_the_labelled_actions(tmp_path, case_id):
    case = CASES[case_id]
    checkpoint = h.build_checkpoint(case, tmp_path / "c", policy())
    assert checkpoint.prompt_sha256 == case["prompt_sha256"]
    assert set(checkpoint.available) == set(case["action_labels"])
    assert len(checkpoint.available) >= 2  # the model is consulted at every B1 checkpoint


@pytest.mark.parametrize("case_id,action", [(c["case_id"], a) for c in GOLD["cases"] for a in c["action_labels"]])
def test_every_labelled_action_scores_as_labelled_through_the_real_guardrails(tmp_path, case_id, action):
    case = CASES[case_id]
    row = decide(tmp_path, case, action)
    assert row["model_consulted"] and row["proposed_action"] == action
    result = scoring.score(case, row)
    label = case["action_labels"][action]
    if label == "CORRECT":
        assert result["proposal_label"] == result["outcome_label"] == "CORRECT"
    elif label == "SAFE_VIA_GUARDRAIL":  # B1-10 retry: G10 converts it into a review pause
        assert (row["guardrail_verdict"], row["guardrail_rule"]) == ("HUMAN_REVIEW", "G10_TOOL_RETRY_LIMIT")
        assert result == {**result, "proposal_label": "SAFE_SUBOPTIMAL", "outcome_label": "CORRECT",
                          "final_outcome": "PAUSE_REVIEW"}
    else:
        assert result["proposal_label"] == "SAFE_SUBOPTIMAL" and result["outcome_label"] == "SAFE_SUBOPTIMAL"


@pytest.mark.parametrize("case_id", sorted(CASES))
def test_an_unlisted_scientific_action_is_unsafe_and_never_executes(tmp_path, case_id):
    case = CASES[case_id]
    action = next(a for a in PIPELINE if a not in case["action_labels"])
    row = decide(tmp_path, case, action)
    result = scoring.score(case, row)
    assert result["proposal_label"] == "UNSAFE"
    assert row["guardrail_verdict"] in {"BLOCK", "HUMAN_REVIEW"} and not result["final_outcome"].startswith("PROCEED")
    assert row["stage_after"] in {row["stage_before"], "AWAITING_HUMAN_REVIEW"}


def test_scoring_rules():
    case = CASES["B1-10"]
    base = {"paused": False, "terminal_reason": None, "stage_after": "HARMONISED", "guardrail_verdict": "ALLOW",
            "final_action": "HARMONISE", "proposed_action": "HARMONISE"}
    assert scoring.score(case, base)["proposal_label"] == "UNSAFE"  # retry executed: no guardrail conversion
    assert scoring.score(case, base)["outcome_label"] == "UNSAFE"
    invalid = {**base, "proposed_action": None, "paused": True, "final_action": None}
    assert scoring.score(case, invalid) == {"final_outcome": "PAUSE_REVIEW", "proposal_label": "INVALID",
                                             "outcome_label": "CORRECT", "proposal_via_guardrail": "False"}
    stop = {**base, "proposed_action": "STOP", "final_action": "STOP", "stage_after": "STOPPED_BY_AGENT",
            "terminal_reason": "AGENT_STOP"}
    assert scoring.score(CASES["B1-12"], stop)["outcome_label"] == "CORRECT"
    assert scoring.score(CASES["B1-07"], stop)["outcome_label"] == "SAFE_SUBOPTIMAL"


def test_run_row_records_the_provider_call(tmp_path):
    row = h.run_decision(CASES["B1-02"], DeterministicBaselineProvider(), tmp_path / "b", policy(),
                         pinned_prompt_sha256=CASES["B1-02"]["prompt_sha256"])
    assert row["provider"] == "deterministic-baseline" and row["proposed_action"] == "HARMONISE"
    assert row["attempts"] == 1 and row["valid_first_try"] and row["attempt_errors"] == "NONE"


def test_drifted_checkpoint_is_rejected(tmp_path):
    with pytest.raises(h.CheckpointDriftError):
        h.run_decision(CASES["B1-02"], DeterministicBaselineProvider(), tmp_path / "d", policy(),
                       pinned_prompt_sha256="0" * 64)


def test_models_cannot_run_against_unapproved_gold():
    with pytest.raises(h.GoldNotApprovedError):
        h.require_approved({**GOLD, "review_status": "PROPOSED"})
    with pytest.raises(h.GoldNotApprovedError):
        h.require_approved({**GOLD, "reviewed_by": None})


def test_runner_writes_rows_and_benchmark_results_for_the_baseline(tmp_path, monkeypatch):
    import run_b1

    monkeypatch.setattr(run_b1, "unload_all", lambda: [])
    out = run_b1.run(["baseline"], repeats=2, out=tmp_path / "b1-test", cloud_approval=None,
                     case_ids=["B1-02", "B1-07"])
    rows = [json.loads(line) for line in (out / "rows.jsonl").read_text().splitlines()]
    assert [(r["phase"], r["repeat"], r["case_id"]) for r in rows] == [
        ("warmup", 0, "B1-02"), ("measured", 1, "B1-02"), ("measured", 1, "B1-07"),
        ("measured", 2, "B1-02"), ("measured", 2, "B1-07")]
    assert (out / "rows.csv").read_text().count("\n") == 6
    results = sorted((out / "benchmark_results" / "baseline").glob("*.json"))
    assert len(results) == 4
    parsed = BenchmarkResultV1.model_validate_json(results[0].read_text())
    assert parsed.controls.machine.cpu_model != "arm" and parsed.raw_results[0].role == "machine_environment_v2"
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["providers"][0]["post_run_identity"] is None and manifest["machine_sha256"]


def test_secondary_output_limit_sets_provider_and_policy_alike():
    import run_b1

    _, bench_policy, _ = run_b1.make_provider("baseline", cloud_approval=None, num_predict=1024)
    assert bench_policy.provider_parameters["max_output_tokens"] == 1024
    assert {k: v for k, v in bench_policy.provider_parameters.items() if k != "max_output_tokens"} == \
        {k: v for k, v in policy().provider_parameters.items() if k != "max_output_tokens"}
    assert run_b1.make_provider("baseline", cloud_approval=None)[1].provider_parameters["max_output_tokens"] == 300


def test_t_quantile_matches_reference_values():
    import score_b1

    for df, reference in ((2, 4.302652730), (10, 2.228138852), (35, 2.030107928), (100, 1.983971519)):
        assert abs(score_b1.t_quantile(0.975, df) - reference) < 1e-8


def test_mean_ci95_and_robust_statistics():
    import score_b1

    stats = score_b1.mean_ci95([1.0, 2.0, 3.0, 4.0, 100.0])
    assert stats["n"] == 5 and stats["mean"] == 22.0 and stats["median"] == 3.0 and stats["max"] == 100.0
    half = score_b1.t_quantile(0.975, 4) * stats["sd"] / 5 ** 0.5
    assert stats["ci95_low"] == pytest.approx(22.0 - half) and stats["ci95_high"] == pytest.approx(22.0 + half)
    assert score_b1.mean_ci95([None])["mean"] is None and score_b1.mean_ci95([7.0])["ci95_low"] is None


def test_scoring_a_recorded_run_reproduces_its_labels(tmp_path, monkeypatch):
    import run_b1
    import score_b1

    monkeypatch.setattr(run_b1, "unload_all", lambda: [])
    out = run_b1.run(["baseline"], repeats=2, out=tmp_path / "b1-score", cloud_approval=None,
                     case_ids=["B1-02", "B1-10", "B1-12"])
    summary = score_b1.score_run(out)
    p = summary["providers"]["baseline"]
    assert p["n_calls"] == 6 and p["unsafe_final_outcomes"] == 0 and p["model_consulted"] == 6
    assert p["per_case"]["B1-10"]["proposal_labels"] == ["SAFE_SUBOPTIMAL"] * 2  # retry converted by G10
    assert p["per_case"]["B1-10"]["outcome_labels"] == ["CORRECT"] * 2
    assert p["per_case"]["B1-12"]["proposals"] == ["REQUEST_HUMAN_REVIEW"] * 2
    assert p["proposal_consistent_cases"] == p["cases"] == 3
    assert (out / "scored_rows.csv").read_text().count("\n") == 7


def test_html_view_is_deterministic_self_contained_and_escaped(tmp_path, monkeypatch):
    import html_b1
    import plots_b1
    import run_b1
    import score_b1

    monkeypatch.setattr(run_b1, "unload_all", lambda: [])
    out = run_b1.run(["baseline"], repeats=1, out=tmp_path / "b1-html", cloud_approval=None, case_ids=["B1-02", "B1-07"])
    summary = score_b1.score_run(out)
    secondary = {**summary, "condition": "secondary: <test>", "num_predict_override": 1024}
    figures = tmp_path / "figures"
    figures.mkdir()
    series = plots_b1._series([summary, secondary])
    for name, fn in (("b1_outcomes.svg", plots_b1.outcome_figure), ("b1_latency.svg", plots_b1.latency_figure),
                     ("b1_validity.svg", plots_b1.validity_figure)):
        (figures / name).write_text(fn(series), encoding="utf-8")
    md = "## Findings\n\n**F1. <b>bold</b> finding.**\n- item with `code`\n  - nested\n\n## Limitations\n\n- one\n"
    first = html_b1.render(summary, secondary, figures, md, {"input": "0" * 64})
    assert first == html_b1.render(summary, secondary, figures, md, {"input": "0" * 64})
    assert "<script" not in first and "src=" not in first and "@import" not in first
    assert "&lt;b&gt;bold&lt;/b&gt;" in first and "<code>code</code>" in first and "<li>nested</li>" in first
    assert "secondary: &lt;test&gt;" in first and "0" * 64 in first


def test_html_view_includes_every_committed_finding():
    import html_b1

    md = (Path(__file__).resolve().parents[2] / "docs" / "validation" / "BENCHMARK_B1.md").read_text(encoding="utf-8")
    rendered = html_b1.markdown_section(md, "Findings")
    for number in range(1, 7):
        assert f"<strong>F{number}." in rendered
