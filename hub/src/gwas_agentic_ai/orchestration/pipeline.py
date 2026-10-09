"""Deterministic governed run: build resolution -> build gate -> harmonisation, recorded in results/<run_id>/."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gwas_agentic_ai.contracts.base import ReferenceIdentityV1
from gwas_agentic_ai.provenance.run_store import RunStore
from gwas_agentic_ai.tools.build_resolver import (
    BuildGateOutcome,
    BuildGatePolicyV1,
    BuildReferenceInputV1,
    BuildResolverPort,
    BuildResolverRequestV1,
    evaluate_build_gate,
    load_build_references,
)
from gwas_agentic_ai.tools.harmonisation import (
    HarmonisationAdapterError,
    HarmonisationEscalationError,
    HarmonisationPort,
    HarmonisationRequestV1,
)
from gwas_agentic_ai.tools.harmonisation.validation import qc_gate_consistency


@dataclass(frozen=True)
class RunResult:
    run_id: str
    status: str
    path: Path
    index_entry: dict[str, Any]


def _qc_report(output_dir: Path, prefix: str) -> dict[str, Any]:
    metrics_path = output_dir / f"{prefix}.qc_metrics.json"
    if not metrics_path.exists():
        return {}
    stages = {stage["stage"]: stage.get("details", {}) for stage in json.loads(metrics_path.read_text())["stages"]}
    return {
        "drop_gate": stages.get("drop_gate"),
        "reference_mismatch_gate": stages.get("reference_mismatch_gate"),
        "palindrome_policy": stages.get("palindrome_policy"),
        "qc_filtering": stages.get("qc_filtering"),
        "source": f"outputs/harmonisation/{metrics_path.name}",
    }


_QC_GATES = ("drop_gate", "reference_mismatch_gate")


def qc_gate_checks(qc_report: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Each QC gate's stored verdict checked against its own numbers (a missing gate is UNCHECKABLE)."""
    return {name: qc_gate_consistency(qc_report.get(name) or {}, name) for name in _QC_GATES}


def harmonisation_status(qc_report: dict[str, Any]) -> tuple[str, list[str]]:
    """COMPLETED only when both harmoniser QC gates (DL-003 drop gate, DL-005 SNV mismatch gate) pass consistently.

    As in the Supervisor, a gate whose stored verdict is contradicted by, or cannot be checked against, its own
    numbers requires review (`<gate>:QC_GATE_INCONSISTENT` / `<gate>:QC_GATE_UNCHECKABLE`) whatever the verdict says.
    """
    reasons = []
    for name, check in qc_gate_checks(qc_report).items():
        if check["status"] != "CONSISTENT":
            reasons.append(f"{name}:QC_GATE_{check['status']}")
        elif qc_report[name]["requires_review"]:
            reasons.append(name)
    return ("HUMAN_REVIEW_REQUIRED" if reasons else "COMPLETED"), reasons


def run_build_and_harmonise(
    *,
    run_id: str,
    summary_path: Path,
    gate_policy: BuildGatePolicyV1,
    mapping_path: Path,
    study_config_path: Path,
    qc_profile_path: Path,
    reference_bundle_path: Path,
    harmonisation_references: list[ReferenceIdentityV1],
    build_port: BuildResolverPort,
    harmonisation_port: HarmonisationPort,
    build_references: tuple[BuildReferenceInputV1 | None, BuildReferenceInputV1 | None] | None = None,
    metadata_path: Path | None = None,
    palindrome_eaf_rule: bool = False,
    store: RunStore | None = None,
) -> RunResult:
    """Run one governed build -> harmonise pass; every outcome is finalized in the run store.

    ``build_references=None`` loads the registered paired references (position indexes by default).
    Statuses: COMPLETED, HUMAN_REVIEW_REQUIRED (build gate or a QC gate), STOPPED, ESCALATED, FAILED.
    """
    store = store or RunStore()
    run = store.create(run_id)
    grch37, grch38 = build_references if build_references is not None else load_build_references()
    options = {} if grch37 and grch38 else {"options": {"validate_coordinates": False, "infer_coordinates": False}}
    resolution = build_port.resolve(
        BuildResolverRequestV1(
            run_id=run_id,
            resolution_id=f"{run_id}:build",
            summary_path=summary_path,
            metadata_path=metadata_path,
            grch37_reference=grch37,
            grch38_reference=grch38,
            gate_policy=gate_policy,
            **options,
        )
    )
    gate = evaluate_build_gate(resolution)
    provenance: dict[str, Any] = {
        "summary_path": str(Path(summary_path).resolve()),
        "run_flags": {"palindrome_eaf_rule": palindrome_eaf_rule},
        "build_resolution": resolution.model_dump(mode="json"),
        "build_gate": gate.model_dump(mode="json"),
    }
    qc_report: dict[str, Any] = {}
    if gate.outcome == BuildGateOutcome.HUMAN_REVIEW_REQUIRED:
        status = "HUMAN_REVIEW_REQUIRED"
    elif gate.outcome == BuildGateOutcome.STOP:
        status = "STOPPED"
    else:
        output_dir = run.outputs / "harmonisation"
        output_dir.mkdir()
        prefix = f"{run_id}-canonical-grch37"
        request = HarmonisationRequestV1(
            run_id=run_id,
            harmonisation_id=f"{run_id}:harmonisation",
            input_path=summary_path,
            build_resolution=resolution,
            mapping_path=mapping_path,
            study_config_path=study_config_path,
            qc_profile_path=qc_profile_path,
            reference_bundle_path=reference_bundle_path,
            references=harmonisation_references,
            output_dir=output_dir,
            output_prefix=prefix,
            palindrome_eaf_rule=palindrome_eaf_rule,
        )
        try:
            manifest = harmonisation_port.harmonise(request)
        except HarmonisationEscalationError as escalation:
            status = "ESCALATED"
            qc_report = {"escalation": escalation.escalation}
        except HarmonisationAdapterError as error:
            # Fail closed but never lose the run: outputs, QC metrics and the error are kept.
            status = "FAILED"
            qc_report = {**_qc_report(output_dir, prefix), "error": {"type": type(error).__name__, "message": str(error)}}
        else:
            provenance["harmonisation_manifest"] = manifest.model_dump(mode="json")
            qc_report = _qc_report(output_dir, prefix)
            status, reasons = harmonisation_status(qc_report)
            qc_report["gate_consistency"] = qc_gate_checks(qc_report)
            qc_report["review_reasons"] = reasons
    entry = store.finalize(run, kind="build_and_harmonise", status=status, provenance=provenance, qc_report=qc_report)
    return RunResult(run_id=run_id, status=status, path=run.path, index_entry=entry)
