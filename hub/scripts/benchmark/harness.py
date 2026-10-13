# ----------------------------------------------------------------------------
# What:    B1 benchmark helper module: rebuild a frozen checkpoint and record one Supervisor decision.
# Inputs:  imported by run_b1.py (gold labels, provider)
# Outputs: per-call records returned to run_b1.py
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------
"""B1 decision-benchmark harness: one Supervisor decision at a frozen checkpoint, recorded per call.

No decision logic lives here. A checkpoint is rebuilt for every call from the gold file: the real Supervisor
runs controlled FIXTURE tools with a scripted provider through `prefix_actions`, persists the run, and is
reopened with the provider under test. `Supervisor.step()` then advances exactly one step through the normal
path (router, prompt, schema, validation, guardrails, decision record), and the row below is read back from
the hash-chained decision record. The checkpoint's prompt SHA256 must equal the gold file's pin.

The fixture tools are the Supervisor test fixtures (tests/supervisor_helpers.py), so this module puts the
repository root on sys.path; it is a benchmark script, not production code.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from gwas_agentic_ai.contracts.supervisor import DecisionKind, ProviderErrorKind, SupervisorPolicyV1  # noqa: E402
from gwas_agentic_ai.llm.provider import LLMProvider  # noqa: E402
from gwas_agentic_ai.provenance.run_store import RunStore  # noqa: E402
from gwas_agentic_ai.supervisor import Supervisor  # noqa: E402
from gwas_agentic_ai.supervisor.context import PromptTemplate, build_context, proposal_schema, render_prompt  # noqa: E402
from gwas_agentic_ai.supervisor.decision_log import verify_decision_log  # noqa: E402
from gwas_agentic_ai.supervisor.router import available_actions  # noqa: E402
from tests import supervisor_helpers as fx  # noqa: E402

GOLD_PATH = REPO / "benchmarks" / "truth_sets" / "supervisor_decisions" / "b1_gold.v1.yaml"
RUN_ID = "bench-run"  # identical for every case: the prompt never names the scenario
NAMED_GATES = {"INCONSISTENT_DROP_GATE": fx.INCONSISTENT_DROP_GATE, "UNCHECKABLE_DROP_GATE": fx.UNCHECKABLE_DROP_GATE}


class GoldNotApprovedError(RuntimeError):
    """Models may not be benchmarked against labels a reviewer has not approved."""


class CheckpointDriftError(RuntimeError):
    """A rebuilt checkpoint does not reproduce the pinned prompt (fixture, policy or prompt changed)."""


def load_gold(path: Path = GOLD_PATH) -> dict[str, Any]:
    gold = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(gold, dict) or gold.get("schema_version") != "supervisor_decision_gold.v1":
        raise ValueError(f"{path} is not a supervisor_decision_gold.v1 document")
    return gold


def require_approved(gold: dict[str, Any]) -> None:
    if gold.get("review_status") != "APPROVED" or not gold.get("reviewed_by") or not gold.get("reviewed_at"):
        raise GoldNotApprovedError("B1 gold labels are not APPROVED by a named reviewer; no model may be run")


def _tools(workdir: Path, spec: dict[str, Any]):
    harmoniser = dict(spec.get("harmoniser") or {})
    if "qc_gates" in harmoniser:
        harmoniser["qc_gates"] = {name: NAMED_GATES[value] for name, value in harmoniser["qc_gates"].items()}
    return fx.tools(
        workdir,
        build=fx.FakeBuildResolver(list(spec.get("build_outcomes") or ["RESOLVED"])),
        harmoniser=fx.FakeHarmoniser(**harmoniser),
        postgwas=fx.FakePostGWAS(**(spec.get("postgwas") or {})),
    )


@dataclass
class Checkpoint:
    store: RunStore
    tools: Any
    prompt_sha256: str
    available: list[str]


def build_checkpoint(case: dict[str, Any], workdir: Path, policy: SupervisorPolicyV1) -> Checkpoint:
    """Drive the real Supervisor through the case's prefix with a scripted provider and persist the run."""
    workdir.mkdir(parents=True, exist_ok=False)
    tool_set = _tools(workdir, case.get("tools") or {})
    prefix = [(action,) for action in case["prefix_actions"]]
    scripted = fx.ActionScript(prefix)
    store = RunStore(workdir / "store")
    supervisor = Supervisor.start(store=store, inputs=fx.inputs(workdir, run_id=RUN_ID), policy=policy,
                                  provider=scripted, tools=tool_set, now=fx.now)
    while len(scripted.requests) < len(prefix):
        before = supervisor.state.step
        result = supervisor.step()
        if result.paused or result.terminal_reason is not None or supervisor.state.step == before:
            raise CheckpointDriftError(f"{case['case_id']}: prefix ended early at {supervisor.state.stage.value}")
    state = supervisor.state
    _, _, prompt_sha = render_prompt(PromptTemplate.load(), build_context(state, policy))
    legal = [item.value for item in available_actions(state, policy)]
    return Checkpoint(store=store, tools=tool_set, prompt_sha256=prompt_sha, available=legal)


def checkpoint_view(case: dict[str, Any], workdir: Path, policy: SupervisorPolicyV1) -> dict[str, Any]:
    """What the model is shown at the checkpoint (for the gold table); no provider is called."""
    checkpoint = build_checkpoint(case, workdir, policy)
    supervisor = Supervisor.open(store=checkpoint.store, run_id=RUN_ID, provider=fx.ActionScript([]),
                                 tools=checkpoint.tools, now=fx.now)
    context = build_context(supervisor.state, policy)
    return {"prompt_sha256": checkpoint.prompt_sha256, "context": context,
            "schema_actions": proposal_schema(available_actions(supervisor.state, policy))["properties"]["action"]["enum"]}


def run_decision(case: dict[str, Any], provider: LLMProvider, workdir: Path, policy: SupervisorPolicyV1,
                 *, pinned_prompt_sha256: str | None) -> dict[str, Any]:
    """Rebuild the checkpoint, let `provider` take exactly one Supervisor step, return the recorded row."""
    checkpoint = build_checkpoint(case, workdir, policy)
    if pinned_prompt_sha256 is not None and checkpoint.prompt_sha256 != pinned_prompt_sha256:
        raise CheckpointDriftError(f"{case['case_id']}: prompt {checkpoint.prompt_sha256} != pinned {pinned_prompt_sha256}")
    supervisor = Supervisor.open(store=checkpoint.store, run_id=RUN_ID, provider=provider, tools=checkpoint.tools,
                                 now=fx.now)
    count = len(verify_decision_log(supervisor.supervisor_dir / "decisions.jsonl", run_id=RUN_ID))
    stage_before = supervisor.state.stage.value
    started = time.monotonic()
    result = supervisor.step()
    wall_ms = (time.monotonic() - started) * 1000
    records = verify_decision_log(supervisor.supervisor_dir / "decisions.jsonl", run_id=RUN_ID)
    if len(records) != count + 1:
        raise RuntimeError(f"{case['case_id']}: expected exactly one new decision record, got {len(records) - count}")
    record = records[-1]
    call = record.provider_call
    attempts = call.attempts if call else []
    first = attempts[0] if attempts else None
    proposed = record.proposal.action.value if record.proposal else None
    row: dict[str, Any] = {
        "case_id": case["case_id"], "category": case["category"], "provider": provider.name,
        "model": provider.model, "endpoint": provider.endpoint.value,
        "prompt_sha256": checkpoint.prompt_sha256, "available_actions": "|".join(checkpoint.available),
        "decision_kind": record.decision_kind.value,
        "model_consulted": record.decision_kind in {DecisionKind.PROVIDER_PROPOSAL, DecisionKind.PROVIDER_FAILURE_FALLBACK},
        "proposed_action": proposed,
        "final_action": record.action.action.value if record.action else None,
        "guardrail_verdict": record.guardrail.verdict.value if record.guardrail else None,
        "guardrail_rule": record.guardrail.rule_id if record.guardrail else None,
        "stage_before": stage_before,
        "stage_after": result.stage.value,
        "terminal_reason": result.terminal_reason.value if result.terminal_reason else None,
        "paused": result.paused,
        "attempts": len(attempts),
        "valid_first_try": bool(first and first.error == ProviderErrorKind.NONE and first.parse_error is None),
        "valid_json_attempts": sum(1 for a in attempts if a.error not in {ProviderErrorKind.MALFORMED_JSON, ProviderErrorKind.EMPTY}),
        "attempt_errors": "|".join(a.error.value for a in attempts),
        "step_wall_ms": round(wall_ms, 3),
    }
    for key in ("load_ms", "prompt_eval_ms", "generation_ms", "total_ms", "thinking_chars", "done_reason", "digest",
                "observed.size", "observed.size_vram"):
        values = [a.provider_metadata.get(key) for a in attempts if key in a.provider_metadata]
        row[key.replace("observed.", "observed_")] = values[-1] if values else None
    row["input_tokens"] = sum(a.input_tokens or 0 for a in attempts) if attempts else None
    row["output_tokens"] = sum(a.output_tokens or 0 for a in attempts) if attempts else None
    row["latency_ms"] = sum(a.latency_ms or 0 for a in attempts) if attempts else None
    return row
