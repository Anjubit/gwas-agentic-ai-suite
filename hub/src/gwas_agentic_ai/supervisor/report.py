"""Deterministic Supervisor report.

`build_report` assembles one SupervisorReportV1 from trusted sources only: hash-verified tool contract
artifacts, the Supervisor state, and the verified decision log. It performs no scientific calculation
(values are copied from contracts; the only arithmetic is counting records/rows that already exist).
`render_markdown` and `report_html.render_html` are pure presentations of that object. Model-written
text (proposal reasons) is never included.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from gwas_agentic_ai.contracts.base import ArtifactRefV1
from gwas_agentic_ai.contracts.build import BuildResolutionV1
from gwas_agentic_ai.contracts.enums import AgentActionName
from gwas_agentic_ai.contracts.evidence import EvidenceBundleV2
from gwas_agentic_ai.contracts.harmonisation import HarmonisationManifestV1
from gwas_agentic_ai.contracts.postgwas import PostGWASResultV1
from gwas_agentic_ai.contracts.supervisor import (
    DecisionKind,
    ExecutionMode,
    StageGateStatus,
    SupervisorDecisionRecordV1,
    SupervisorReportV1,
    SupervisorStateV1,
    SupervisorVerdict,
)
from gwas_agentic_ai.tools.harmonisation.validation import qc_gate_consistency, read_qc_gate

from .artifacts import file_uri_path, load_contract, verify_artifact
from .decision_log import verify_decision_log
from .errors import SupervisorIntegrityError
from .hashing import file_sha256
from .state import state_sha256

DECISION_LOG = "supervisor/decisions.jsonl"
RUN_MANIFEST = "supervisor/run_manifest.json"
FIXTURE_WARNING = "CONTROLLED FIXTURE ORCHESTRATION RUN — NOT A REAL SCIENTIFIC RUN"
LITERATURE_STATEMENT = (
    "Literature retrieval does not establish biological validity, causality, or semantic claim support."
)
LIMITATIONS = [
    "This report documents Supervisor orchestration. It is not biological validation.",
    "All scientific results were produced and validated by deterministic tools; the Supervisor only selected "
    "workflow actions within a deterministic policy.",
    "Gene ranking is deterministic prioritisation, not causal inference.",
    "Effect/other alleles (EA/OA) are never interpreted as genomic REF/ALT.",
    "Literature retrieval establishes retrieval provenance only, not claim support, relevance, entailment, "
    "evidence quality or causality.",
    "Model-stated action reasons are recorded only in the decision log and are not report facts.",
    "Tool execution modes (REAL/FIXTURE/MOCK) are operator declarations recorded in the hashed run state.",
]
_GATE_STATUS = {StageGateStatus.PASSED: "PASS", StageGateStatus.HUMAN_REVIEW: "REVIEW", StageGateStatus.STOP: "STOP"}


def _relative(run_dir: Path, ref: ArtifactRefV1) -> str:
    """Run-relative path for run artifacts; only the file name for operator inputs outside the run."""
    path = file_uri_path(ref.uri)
    try:
        return path.relative_to(run_dir.resolve()).as_posix()
    except ValueError:
        return path.name


def _ref(state: SupervisorStateV1, role: str) -> ArtifactRefV1 | None:
    artifact_id = state.current_roles.get(role)
    return state.artifacts[artifact_id] if artifact_id else None


def _identity(run_dir: Path, ref: ArtifactRefV1 | None) -> dict[str, Any] | None:
    if ref is None:
        return None
    return {"artifact_id": ref.artifact_id, "sha256": ref.sha256, "size_bytes": ref.size_bytes,
            "path": _relative(run_dir, ref)}


def _stage_status(state: SupervisorStateV1, action: AgentActionName) -> dict[str, Any]:
    """Status of an action read from recorded gate results/observations (never inferred)."""
    result = next((item for item in reversed(state.stage_results) if item.action == action), None)
    if result is not None:
        return {"status": _GATE_STATUS[result.gate], "rule_id": result.rule_id, "reason": result.reason,
                "review_gate": result.gate_key.value if result.gate_key else None}
    executed = [a.action_id for a in state.actions if a.action == action]
    failed = [o for o in state.observations if o.action_id in executed and o.status.value == "FAILED"]
    if failed:
        return {"status": "FAILED", "rule_id": None, "reason": failed[-1].errors[0] if failed[-1].errors else "",
                "review_gate": None}
    return {"status": "NOT RUN", "rule_id": None, "reason": "", "review_gate": None}


def _observation_for(state: SupervisorStateV1, action: AgentActionName):
    ids = {a.action_id for a in state.actions if a.action == action}
    return next((o for o in reversed(state.observations) if o.action_id in ids), None)


def _tool(identity) -> dict[str, Any] | None:
    return None if identity is None else identity.model_dump(mode="json", exclude={"schema_version"})


def _build(state: SupervisorStateV1, run_dir: Path) -> dict[str, Any]:
    section = {"gate": _stage_status(state, AgentActionName.RESOLVE_BUILD)}
    ref = _ref(state, "build_resolution")
    if ref is None:
        return section
    resolution = load_contract(ref, BuildResolutionV1)
    section.update(
        resolution_id=resolution.resolution_id, status=resolution.status.value,
        genome_build=resolution.genome_build.value if resolution.genome_build else None,
        confidence=resolution.confidence.value, gate_decision=resolution.gate_decision.value,
        method=resolution.method, input_sha256=resolution.input_artifact.sha256,
        tool=_tool(resolution.provenance.tool), artifact=_identity(run_dir, ref),
        warnings=list(resolution.warnings),
    )
    return section


GATE_LABELS = {"dl003_drop_gate": "DL-003 drop gate", "dl005_reference_mismatch_gate": "DL-005 SNV mismatch gate"}


def gate_warnings(harmonisation: dict[str, Any]) -> list[str]:
    warnings = []
    for key, label in GATE_LABELS.items():
        check = (harmonisation.get(key) or {}).get("consistency") or {}
        if check.get("status") == "INCONSISTENT":
            warnings.append(f"{label} INCONSISTENT: {check['detail']}; the stored verdict is not reliable")
    return warnings


def _harmonisation(state: SupervisorStateV1, run_dir: Path) -> dict[str, Any]:
    section = {"harmonise": _stage_status(state, AgentActionName.HARMONISE),
               "validation": _stage_status(state, AgentActionName.VALIDATE_HARMONISATION)}
    ref = _ref(state, "harmonisation_manifest")
    if ref is None:
        return section
    manifest = load_contract(ref, HarmonisationManifestV1)
    full, ready = manifest.canonical_output, manifest.analysis_ready_output
    lineage = ready.analysis_ready_lineage if ready else None
    section.update(
        status=manifest.status.value, harmonisation_id=manifest.harmonisation_id,
        output_build=manifest.output_build.value, tool=_tool(manifest.tool), manifest=_identity(run_dir, ref),
        h1=_identity(run_dir, _ref(state, "full_harmonisation")),
        h2=_identity(run_dir, _ref(state, "analysis_ready")),
        h1_rows=full.row_count if full else None,
        h1_included_rows=full.included_rows if full else None,
        h2_rows=ready.row_count if ready else None,
        excluded_rows=full.excluded_rows if full else None,
        review_rows=full.review_rows if full else None,
        filtering_policy=f"{lineage.filtering_policy_id}@{lineage.filtering_policy_version}" if lineage else None,
        transformations=[{"transformation": t.transformation.value, "rows_changed": t.rows_changed}
                         for t in manifest.transformations],
    )
    qc_ref = _ref(state, "harmonisation_qc_metrics")
    if qc_ref is not None:
        qc_path = verify_artifact(qc_ref)
        drop = read_qc_gate(qc_path, "drop_gate")
        mismatch = read_qc_gate(qc_path, "reference_mismatch_gate")
        section["dl003_drop_gate"] = {
            "requires_review": drop["requires_review"], "excluded_fraction": drop.get("excluded_fraction"),
            "max_excluded_fraction": drop.get("max_excluded_fraction"),
            "consistency": qc_gate_consistency(drop, "drop_gate"),
        }
        section["dl005_reference_mismatch_gate"] = {
            "requires_review": mismatch["requires_review"],
            "snv_reference_mismatch_fraction": mismatch.get("snv_reference_mismatch_fraction"),
            "max_fraction": mismatch.get("max_fraction"),
            "consistency": qc_gate_consistency(mismatch, "reference_mismatch_gate"),
        }
        section["qc_metrics"] = _identity(run_dir, qc_ref)
    return section


def _data_rows(path: Path) -> int:
    with path.open("r", encoding="utf-8") as handle:
        return max(sum(1 for line in handle if line.strip()) - 1, 0)


def _postgwas(state: SupervisorStateV1, run_dir: Path) -> dict[str, Any]:
    section = {"gate": _stage_status(state, AgentActionName.RUN_POST_GWAS)}
    ref = _ref(state, "postgwas_result")
    if ref is None:
        return section
    result = load_contract(ref, PostGWASResultV1)
    ranking = _ref(state, "gene_ranking")
    section.update(
        status=result.status.value, analysis_id=result.analysis_id, genome_build=result.genome_build.value,
        ancestry=result.ancestry,
        ld_reference_panel=result.ld_reference_panel.reference_id if result.ld_reference_panel else None,
        operations_requested=[op.value for op in result.operations_requested],
        operations_completed=[op.value for op in result.operations_completed],
        result=_identity(run_dir, ref), gene_ranking=_identity(run_dir, ranking),
        gene_ranking_rows=_data_rows(verify_artifact(ranking)) if ranking else None,
        loci=_identity(run_dir, _ref(state, "postgwas_loci")),
        variant_annotations=_identity(run_dir, _ref(state, "variant_annotations")),
        tools=[_tool(tool) for tool in result.tools],
        warnings=list(result.warnings), limitations=list(result.limitations),
    )
    return section


def _literature(state: SupervisorStateV1, run_dir: Path) -> dict[str, Any]:
    section: dict[str, Any] = {"gate": _stage_status(state, AgentActionName.SEARCH_LITERATURE),
                               "statement": LITERATURE_STATEMENT, "retrieved": False}
    observation = _observation_for(state, AgentActionName.SEARCH_LITERATURE)
    if observation is not None:
        section["selection_policy"] = observation.structured_result.get("selection_policy")
        section["top_n"] = observation.structured_result.get("top_n")
        section["selected_targets"] = observation.structured_result.get("selected_targets", [])
        section["biotype_preference"] = observation.structured_result.get("biotype_preference")
    ref = _ref(state, "evidence_bundle")
    if ref is None:
        return section
    bundle = load_contract(ref, EvidenceBundleV2)
    per_source: dict[str, int] = {}
    for query in bundle.query_records:
        per_source[query.source.value] = per_source.get(query.source.value, 0) + len(query.result_identifiers)
    section.update(
        retrieved=True, bundle_artifact_id=bundle.bundle_artifact_id, bundle=_identity(run_dir, ref),
        schema_version=bundle.schema_version,
        request_targets=[t.target_identifier for t in bundle.evidence_request.targets],
        retrieval_tools=[_tool(tool) for tool in bundle.retrieval_tools],
        llm_processing_location=bundle.llm_processing_location.value,
        results_by_source=per_source,
        unique_evidence_items=len(bundle.evidence_items),
        evidence_identifiers=[item.evidence_id for item in bundle.evidence_items],
        queries=[{"target_id": q.target_id, "source": q.source.value, "original_query": q.original_query,
                  "searched_at": q.searched_at.isoformat(), "result_count": len(q.result_identifiers),
                  "error": q.error} for q in bundle.query_records],
        warnings=list(bundle.warnings), interpretation="not performed",
    )
    return section


def _result_label(record: SupervisorDecisionRecordV1) -> str:
    if record.decision_kind == DecisionKind.HUMAN_REVIEW_RESUME:
        return f"RESUMED: {record.review_decision.decision.value}" if record.review_decision else "RESUMED"
    if record.guardrail is not None and record.guardrail.verdict == SupervisorVerdict.BLOCK:
        return "BLOCKED"
    if record.review_request is not None:
        return "REVIEW"
    if record.observation is not None:
        return {"SUCCEEDED": "PASS", "NEEDS_HUMAN_REVIEW": "REVIEW", "BLOCKED": "STOP",
                "FAILED": "FAILED"}[record.observation.status.value]
    if record.terminal_reason is not None:
        return f"STOP: {record.terminal_reason.value}"
    return record.stage_after.value


def _proposed_by(record: SupervisorDecisionRecordV1) -> str:
    if record.decision_kind == DecisionKind.FORCED_SINGLE_ACTION:
        return "deterministic policy (single legal action)"
    if record.decision_kind == DecisionKind.HUMAN_REVIEW_RESUME:
        return f"human reviewer {record.review_decision.reviewer_id}" if record.review_decision else "human reviewer"
    if record.provider_call is not None:
        call = record.provider_call
        return f"{call.provider}" + (f" ({call.model})" if call.model else "")
    return "deterministic policy"


def _decisions(records: list[SupervisorDecisionRecordV1]) -> list[dict[str, Any]]:
    return [
        {"sequence": r.sequence, "step": r.step, "decision_kind": r.decision_kind.value,
         "proposed_by": _proposed_by(r), "action": r.action.action.value if r.action else None,
         "available_actions": [a.value for a in r.available_actions],
         "guardrail": r.guardrail.verdict.value if r.guardrail else None,
         "rule_id": r.guardrail.rule_id if r.guardrail else None,
         "provider_attempts": len(r.provider_call.attempts) if r.provider_call else 0,
         "result": _result_label(r), "stage_after": r.stage_after.value}
        for r in records
    ]


def _provider(records: list[SupervisorDecisionRecordV1]) -> dict[str, Any]:
    calls = [r.provider_call for r in records if r.provider_call is not None]
    first = calls[0] if calls else None
    return {
        "provider": first.provider if first else None, "model": first.model if first else None,
        "endpoint": first.endpoint.value if first else None,
        "prompt_template": f"{first.prompt_template_id}@{first.prompt_template_version}" if first else None,
        "parameters": dict(first.parameters) if first else {},
        "provider_decisions": sum(1 for r in records if r.decision_kind == DecisionKind.PROVIDER_PROPOSAL),
        "forced_decisions": sum(1 for r in records if r.decision_kind == DecisionKind.FORCED_SINGLE_ACTION),
        "provider_attempts": sum(len(call.attempts) for call in calls),
        "invalid_attempts": sum(1 for call in calls for a in call.attempts if a.error.value != "NONE"),
    }


def gate_status(gate: dict[str, Any]) -> str | None:
    """Displayed gate status: INCONSISTENT overrides the stored verdict when its own numbers contradict it."""
    if not gate:
        return None
    if (gate.get("consistency") or {}).get("status") == "INCONSISTENT":
        return "INCONSISTENT"
    return "REVIEW" if gate.get("requires_review") else "PASS"


def _gate_md(gate: dict[str, Any]) -> str:
    status = gate_status(gate)
    if status is None:
        return "NOT RUN"
    numbers = ", ".join(f"{k} {_yn(v)}" for k, v in gate.items() if k not in {"requires_review", "consistency"})
    check = gate.get("consistency") or {}
    return f"{status} (requires review: {_yn(gate.get('requires_review'))}; {numbers}; check {check.get('status', 'n/a')}: {check.get('detail', 'n/a')})"


def build_report(state: SupervisorStateV1, *, kind: str, generated_at: datetime, run_dir: Path) -> SupervisorReportV1:
    log_path = run_dir / DECISION_LOG
    chain: dict[str, Any] = {"relative_path": DECISION_LOG}
    try:
        records = verify_decision_log(log_path, run_id=state.run_id)
        chain.update(chain_verified=True, records=len(records),
                     sha256=file_sha256(log_path) if log_path.exists() else None,
                     head_state_matches=(not records) or records[-1].state_after_sha256 == state_sha256(state))
    except SupervisorIntegrityError as exc:
        records = []
        chain.update(chain_verified=False, error=str(exc))
    failures = []
    for ref in state.artifacts.values():
        try:
            verify_artifact(ref)
        except SupervisorIntegrityError as exc:
            failures.append({"artifact_id": ref.artifact_id, "error": str(exc)})
    summary = _ref(state, "summary_statistics")
    decisions = {item.review_id: item for item in state.review_decisions}
    stages = [
        ("Input", None), ("Build Resolution", AgentActionName.RESOLVE_BUILD),
        ("Harmonisation", AgentActionName.HARMONISE), ("H1/H2 Validation", AgentActionName.VALIDATE_HARMONISATION),
        ("Post-GWAS", AgentActionName.RUN_POST_GWAS), ("Literature Evidence", AgentActionName.SEARCH_LITERATURE),
        ("Report", AgentActionName.GENERATE_REPORT),
    ]
    workflow = []
    for label, action in stages:
        if action is None:
            workflow.append({"stage": label, "action": None,
                             "status": "REGISTERED" if summary is not None else "NOT RUN"})
        else:
            workflow.append({"stage": label, "action": action.value, **_stage_status(state, action)})
    harmonisation = _harmonisation(state, run_dir)
    return SupervisorReportV1(
        run_id=state.run_id,
        generated_at=generated_at,
        report_kind=kind,
        stage=state.stage,
        step=state.step,
        termination_reason=state.terminal_reason,
        execution_mode=state.execution_modes.overall(),
        tool_execution_modes=state.execution_modes,
        provider=_provider(records),
        workflow=workflow,
        input={**(_identity(run_dir, summary) or {}), "filename": file_uri_path(summary.uri).name} if summary else {},
        build=_build(state, run_dir),
        harmonisation=harmonisation,
        postgwas=_postgwas(state, run_dir),
        literature_retrieval=_literature(state, run_dir),
        decisions=_decisions(records),
        human_review={
            "events": len(state.review_requests),
            "pending": state.pending_review.request.review_id if state.pending_review else None,
            "approvals": len(state.approvals),
            "reviews": [
                {"review_id": request.review_id, "reason": request.reason.value, "summary": request.summary,
                 "options": [option.option_id for option in request.options],
                 "decision": decisions[request.review_id].decision.value if request.review_id in decisions else None,
                 "reviewer_id": decisions[request.review_id].reviewer_id if request.review_id in decisions else None,
                 "rationale": decisions[request.review_id].rationale if request.review_id in decisions else None}
                for request in state.review_requests
            ],
        },
        actions=[
            {"action_id": item.action_id, "sequence": item.sequence, "action": item.action.value,
             "requested_by": item.requested_by, "input_artifact_ids": list(item.input_artifact_ids)}
            for item in state.actions
        ],
        observations=[
            {"observation_id": item.observation_id, "action_id": item.action_id, "status": item.status.value,
             "tool": item.tool.name if item.tool else None,
             "execution_mode": item.structured_result.get("execution_mode"), "retryable": item.retryable,
             "output_artifact_ids": [ref.artifact_id for ref in item.output_artifacts],
             "warnings": list(item.warnings), "errors": list(item.errors)}
            for item in state.observations
        ],
        gate_results=list(state.stage_results),
        artifacts=[state.artifacts[key] for key in sorted(state.artifacts)],
        artifact_verification={"checked": len(state.artifacts), "failed": failures},
        provenance={
            "decision_log": chain,
            "state_sha256": state_sha256(state),
            "run_manifest": {"relative_path": RUN_MANIFEST,
                             "note": "written after this report at finalisation; it references this report by SHA256"},
            "checksums": {"relative_path": "SHA256SUMS",
                          "note": "written after this report at finalisation; verify with RunStore.verify(run_id)"},
            "artifact_paths": {ref.artifact_id: _relative(run_dir, ref) for ref in state.artifacts.values()},
        },
        warnings=[*state.warnings, *gate_warnings(harmonisation)],
        limitations=list(LIMITATIONS),
    )


def _yn(value: Any) -> str:
    return "n/a" if value is None else str(value)


def render_markdown(report: SupervisorReportV1) -> str:
    """Pure Markdown presentation of a SupervisorReportV1."""
    b, h, p, lit = report.build, report.harmonisation, report.postgwas, report.literature_retrieval
    lines = [f"# GWAS Agentic AI Run Report — {report.run_id}", ""]
    if report.execution_mode != ExecutionMode.REAL:
        lines += [f"> **{FIXTURE_WARNING}** (execution mode: {report.execution_mode.value})", ""]
    lines += [
        f"- Report kind: {report.report_kind}",
        f"- Generated: {report.generated_at.isoformat()}",
        f"- Final workflow status: {report.stage.value} (step {report.step})",
        f"- Termination reason: {report.termination_reason.value if report.termination_reason else 'not terminated'}",
        f"- Execution mode: {report.execution_mode.value} "
        f"(build {report.tool_execution_modes.build_resolver.value}, harmonisation "
        f"{report.tool_execution_modes.harmonisation.value}, post-GWAS {report.tool_execution_modes.postgwas.value}, "
        f"evidence {report.tool_execution_modes.evidence.value})",
        f"- Decision provider: {_yn(report.provider.get('provider'))} (model {_yn(report.provider.get('model'))}, "
        f"endpoint {_yn(report.provider.get('endpoint'))})",
        "", "## Workflow overview", "",
        " → ".join(f"{w['stage']} [{w['status']}]" for w in report.workflow), "",
        "## Input", "",
        f"- Artifact: {_yn(report.input.get('artifact_id'))} (`{_yn(report.input.get('filename'))}`)",
        f"- SHA256: {_yn(report.input.get('sha256'))}", "",
        "## Genome build", "",
        f"- Resolution: {_yn(b.get('status'))}; build {_yn(b.get('genome_build'))}; confidence {_yn(b.get('confidence'))}; "
        f"gate decision {_yn(b.get('gate_decision'))}",
        f"- Gate result: {b['gate']['status']} ({_yn(b['gate']['rule_id'])})",
        f"- Tool: {_yn((b.get('tool') or {}).get('name'))} {_yn((b.get('tool') or {}).get('version'))}; "
        f"execution mode {report.tool_execution_modes.build_resolver.value}",
        f"- Artifact: {_yn((b.get('artifact') or {}).get('artifact_id'))} "
        f"(SHA256 {_yn((b.get('artifact') or {}).get('sha256'))})", "",
        "## Harmonisation", "",
        f"- H1 rows: {_yn(h.get('h1_rows'))} (included {_yn(h.get('h1_included_rows'))}, excluded "
        f"{_yn(h.get('excluded_rows'))}, review {_yn(h.get('review_rows'))}); H2 analysis-ready rows: {_yn(h.get('h2_rows'))}",
        f"- Filtering policy: {_yn(h.get('filtering_policy'))}",
        *[f"- {label}: {_gate_md(h.get(key) or {})}" for key, label in GATE_LABELS.items()],
        f"- Harmonise: {h['harmonise']['status']}; H1/H2 validation: {h['validation']['status']} "
        f"({_yn(h['validation']['rule_id'])})",
        f"- H1: {_yn((h.get('h1') or {}).get('artifact_id'))} (SHA256 {_yn((h.get('h1') or {}).get('sha256'))})",
        f"- H2: {_yn((h.get('h2') or {}).get('artifact_id'))} (SHA256 {_yn((h.get('h2') or {}).get('sha256'))})",
        f"- Tool: {_yn((h.get('tool') or {}).get('name'))}; execution mode {report.tool_execution_modes.harmonisation.value}", "",
        "## Post-GWAS", "",
        f"- Status: {_yn(p.get('status'))}; gate {p['gate']['status']}; operations completed: "
        f"{', '.join(p.get('operations_completed') or []) or 'n/a'}",
        f"- Result: {_yn((p.get('result') or {}).get('artifact_id'))} (SHA256 {_yn((p.get('result') or {}).get('sha256'))})",
        f"- Gene ranking: {_yn((p.get('gene_ranking') or {}).get('artifact_id'))} "
        f"({_yn(p.get('gene_ranking_rows'))} ranked genes; SHA256 {_yn((p.get('gene_ranking') or {}).get('sha256'))})",
        f"- Tools: {', '.join(t['name'] for t in p.get('tools') or []) or 'n/a'}; execution mode {report.tool_execution_modes.postgwas.value}",
        "", "## Literature evidence", "",
        f"- Target selection policy: {_yn(lit.get('selection_policy'))} (top {_yn(lit.get('top_n'))})",
        *([f"- Biotype preference: {lit['biotype_preference']['preferred_biotype']}; "
           f"{lit['biotype_preference']['basis']} ({lit['biotype_preference']['reason']})"]
          if lit.get("biotype_preference") else []),
        *[f"- Rank {t['rank']}: {t['gene']} (tool rank {t.get('tool_rank')}; evidence tier {t.get('evidence_tier')})"
          for t in lit.get("selected_targets") or []],
    ]
    if lit.get("retrieved"):
        lines += [
            f"- Results by source: " + ", ".join(f"{k} {v}" for k, v in sorted(lit["results_by_source"].items())),
            f"- Unique evidence items: {lit['unique_evidence_items']}; interpretation: not performed",
            f"- Bundle: {lit['bundle_artifact_id']} ({lit['schema_version']}, SHA256 {lit['bundle']['sha256']})",
            *[f"- {q['source']} `{q['original_query']}`: {q['result_count']} results"
              + (f" (error: {q['error']})" if q["error"] else "") for q in lit["queries"]],
        ]
    else:
        lines.append("- No literature retrieval in this run.")
    lines += [f"- {lit['statement']}", "", "## Supervisor decisions", "",
              "| Step | Proposed by | Action | Guardrail | Rule | Result |", "|---|---|---|---|---|---|",
              *[f"| {d['sequence']} | {d['proposed_by']} | {_yn(d['action'])} | {_yn(d['guardrail'])} | "
                f"{_yn(d['rule_id'])} | {d['result']} |" for d in report.decisions],
              "", "## Scientific gate results", "",
              "| Action | Gate | Review gate | Rule | Reason |", "|---|---|---|---|---|",
              *[f"| {g.action.value} | {g.gate.value} | {g.gate_key.value if g.gate_key else ''} | {g.rule_id} | {g.reason} |"
                for g in report.gate_results],
              "", "## Human review", "",
              f"- Review events: {report.human_review['events']}; pending: {_yn(report.human_review['pending'])}; "
              f"approvals: {report.human_review['approvals']}",
              *[f"- {r['review_id']}: {r['reason']} → {r['decision'] or 'pending'}"
                + (f" by {r['reviewer_id']}" if r["reviewer_id"] else "") for r in report.human_review["reviews"]],
              "", "## Provenance and reproducibility", ""]
    log = report.provenance["decision_log"]
    lines += [
        f"- Decision log: `{log['relative_path']}` — chain verified: {log.get('chain_verified')}; records: "
        f"{_yn(log.get('records'))}; SHA256 {_yn(log.get('sha256'))}",
        f"- State SHA256: {report.provenance['state_sha256']}",
        f"- Run manifest: `{report.provenance['run_manifest']['relative_path']}` ({report.provenance['run_manifest']['note']})",
        f"- Checksums: `{report.provenance['checksums']['relative_path']}` ({report.provenance['checksums']['note']})",
        f"- Artifact hash verification at report time: {report.artifact_verification['checked'] - len(report.artifact_verification['failed'])}"
        f"/{report.artifact_verification['checked']} verified", "",
        "| Artifact | Role | Path | SHA256 |", "|---|---|---|---|",
        *[f"| {a.artifact_id} | {a.role} | {report.provenance['artifact_paths'].get(a.artifact_id, '')} | {a.sha256} |"
          for a in report.artifacts],
        "", "## Warnings", "", *([f"- {w}" for w in report.warnings] or ["- none"]),
        "", "## Limitations", "", *[f"- {item}" for item in report.limitations], "",
    ]
    return "\n".join(lines)
