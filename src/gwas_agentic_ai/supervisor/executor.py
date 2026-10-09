"""Fixed tool dispatch: each allowlisted scientific action maps to one registered typed interface.

Requests are built only from operator-supplied SupervisorRunInputsV1, the versioned policy, and verified
artifacts already registered in state. Nothing from the provider (except the validated action name)
reaches a tool. There is no command, path, URL, or parameter dispatch.
"""

from __future__ import annotations

import csv
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from gwas_agentic_ai.contracts.agent import (
    AgentActionV1,
    AgentObservationV1,
    HumanReviewReason,
    ObservationStatus,
)
from gwas_agentic_ai.contracts.base import ArtifactRefV1, ProvenanceLinkV1, ToolIdentityV1
from gwas_agentic_ai.contracts.build import BuildResolutionStatus, BuildResolutionV1
from gwas_agentic_ai.contracts.enums import AgentActionName, GateDecision, GenomeBuild, ResultStatus
from gwas_agentic_ai.contracts.evidence import (
    EvidenceQueryPolicyV1,
    EvidenceRequestV1,
    EvidenceSource,
    EvidenceTargetType,
    EvidenceTargetV1,
    QueryExpansionMethod,
)
from gwas_agentic_ai.contracts.harmonisation import HarmonisationManifestV1
from gwas_agentic_ai.contracts.postgwas import PostGWASResultV1
from gwas_agentic_ai.contracts.sumstats import CanonicalArtifactRole
from gwas_agentic_ai.contracts.supervisor import (
    EvidenceTargetPolicyV1,
    ReviewGate,
    StageGateStatus,
    StageResultV1,
    SupervisorPolicyV1,
    SupervisorStateV1,
    TerminalReason,
    ToolExecutionModesV1,
)
from gwas_agentic_ai.tools.build_resolver.errors import BuildResolverAdapterError, InputMutationError
from gwas_agentic_ai.tools.build_resolver.gating import BuildGateOutcome, evaluate_build_gate
from gwas_agentic_ai.tools.build_resolver.interface import BuildResolverPort, BuildResolverRequestV1
from gwas_agentic_ai.tools.evidence.errors import (
    EvidenceError,
    EvidenceExecutionError,
    EvidenceGateError,
    EvidenceInputError,
)
from gwas_agentic_ai.tools.evidence.interface import EvidencePort
from gwas_agentic_ai.tools.harmonisation.analysis_ready import FILTERING_POLICY_ID, FILTERING_POLICY_VERSION
from gwas_agentic_ai.tools.harmonisation.errors import (
    HarmonisationAdapterError,
    HarmonisationArtifactError,
    HarmonisationEscalationError,
    HarmonisationExecutionError,
    HarmonisationGateError,
)
from gwas_agentic_ai.tools.harmonisation.interface import HarmonisationPort, HarmonisationRequestV1
from gwas_agentic_ai.tools.harmonisation.validation import qc_gate_consistency, read_qc_gate
from gwas_agentic_ai.tools.postgwas.errors import (
    PostGWASAdapterError,
    PostGWASArtifactError,
    PostGWASExecutionError,
    PostGWASGateError,
    PostGWASInputError,
)
from gwas_agentic_ai.tools.postgwas.interface import PostGWASPort, PostGWASRequestV1
from gwas_agentic_ai.tools.postgwas.validation import validate_analysis_ready_lineage

from .artifacts import artifact_ref, load_contract, verify_artifact, write_contract
from .errors import SupervisorIntegrityError
from .inputs import SupervisorRunInputsV1
from .report import build_report, render_markdown
from .report_html import render_html

SUPERVISOR_TOOL_VERSION = "1.0.0"
_TARGET_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

RETRYABLE_ERRORS = (HarmonisationExecutionError, PostGWASExecutionError, EvidenceExecutionError)
GATE_ERRORS = (HarmonisationGateError, PostGWASGateError, EvidenceGateError)
TOOL_ERRORS = (BuildResolverAdapterError, HarmonisationAdapterError, PostGWASAdapterError, EvidenceError)


@dataclass(frozen=True)
class SupervisorTools:
    """The registered typed interfaces plus their operator-declared execution modes.

    Real adapters and test doubles implement the same Ports; the declaration (REAL/FIXTURE/MOCK) is
    recorded in the hashed run state and every observation, and is never inferred.
    """

    build_resolver: BuildResolverPort
    harmonisation: HarmonisationPort
    postgwas: PostGWASPort
    evidence: EvidencePort
    execution_modes: ToolExecutionModesV1


@dataclass(frozen=True)
class ExecutionResult:
    observation: AgentObservationV1
    dispatched_tool: str
    tool_identity: ToolIdentityV1 | None
    produced: tuple[tuple[str, ArtifactRefV1], ...] = ()
    stage_result: StageResultV1 | None = None
    terminal_reason: TerminalReason | None = None
    review_reason: HumanReviewReason | None = None
    warnings: tuple[str, ...] = field(default_factory=tuple)


@dataclass
class _Draft:
    """Mutable working record for one tool call; folded into an immutable ExecutionResult."""

    gate: StageGateStatus = StageGateStatus.PASSED
    gate_key: ReviewGate | None = None
    rule_id: str = "STAGE_COMPLETED"
    reason: str = "deterministic stage completed"
    produced: list[tuple[str, ArtifactRefV1]] = field(default_factory=list)
    structured: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    tool: ToolIdentityV1 | None = None
    output_contract: str | None = None
    review_reason: HumanReviewReason | None = None


class _ValidationFailure(Exception):
    def __init__(self, rule_id: str, reason: str) -> None:
        super().__init__(reason)
        self.rule_id = rule_id


TOOL_MODE_KEY: dict[AgentActionName, str] = {
    AgentActionName.RESOLVE_BUILD: "build_resolver",
    AgentActionName.HARMONISE: "harmonisation",
    AgentActionName.RUN_POST_GWAS: "postgwas",
    AgentActionName.SEARCH_LITERATURE: "evidence",
}

DISPATCH: dict[AgentActionName, str] = {
    AgentActionName.RESOLVE_BUILD: "BuildResolverPort",
    AgentActionName.HARMONISE: "HarmonisationPort",
    AgentActionName.VALIDATE_HARMONISATION: "deterministic H1/H2 validation + DL-003/DL-005 gates",
    AgentActionName.RUN_POST_GWAS: "PostGWASPort",
    AgentActionName.SEARCH_LITERATURE: "EvidencePort",
    AgentActionName.GENERATE_REPORT: "deterministic Supervisor report",
}


def _hub_tool(name: str) -> ToolIdentityV1:
    return ToolIdentityV1(name=name, version=SUPERVISOR_TOOL_VERSION, repository="gwas-agentic-ai")


def select_evidence_targets(
    path: Path, policy: EvidenceTargetPolicyV1
) -> tuple[list[dict[str, Any]], list[str]]:
    """Top-N genes in the post-GWAS tool's own rank order (ties by symbol); fail closed on invalid ranks."""
    ordered, warnings = rank_evidence_candidates(path, policy)
    return ordered[: policy.top_n], warnings


def apply_biotype_preference(
    ordered: list[dict[str, Any]],
    policy: EvidenceTargetPolicyV1,
    biotypes: dict[str, str] | None,
    unavailable_reason: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    """Keep only ranked genes of policy.preferred_biotype (rank order, top N); otherwise fall back and say why.

    Biotypes come from the checksummed gene reference by gene_id. A gene absent from it is NOT_IN_GENE_REFERENCE
    and never preferred. Returns (selected, preference record, warnings); ranks are never changed.
    """
    preferred = policy.preferred_biotype
    record: dict[str, Any] = {"preferred_biotype": preferred}
    if biotypes is None:
        record.update(basis="FALLBACK_BIOTYPE_UNAVAILABLE", reason=unavailable_reason or "no biotype source")
        return ordered[: policy.top_n], record, [f"biotype preference not applied: {record['reason']}"]
    annotated = [{**item, "biotype": biotypes.get(item.get("gene_id") or "", "NOT_IN_GENE_REFERENCE")}
                 for item in ordered]
    warnings = [f"ranked gene {item['gene']} is not in the gene reference; biotype unknown"
                for item in annotated if item["biotype"] == "NOT_IN_GENE_REFERENCE"]
    matching = [item for item in annotated if item["biotype"] == preferred]
    if matching:
        record.update(basis="PREFERRED_BIOTYPE",
                      reason=f"{len(matching)} ranked gene(s) with biotype {preferred}; others not selected")
        return matching[: policy.top_n], record, warnings
    record.update(basis="FALLBACK_NO_PREFERRED_BIOTYPE",
                  reason=f"no ranked gene has biotype {preferred}; top {policy.top_n} by rank regardless of biotype")
    return annotated[: policy.top_n], record, [*warnings, record["reason"]]


def rank_evidence_candidates(
    path: Path, policy: EvidenceTargetPolicyV1
) -> tuple[list[dict[str, Any]], list[str]]:
    """All selectable genes in the post-GWAS tool's own rank order (ties by symbol); fail closed on invalid ranks.

    The rank is read from the authoritative gene-ranking artifact; nothing is re-scored here.
    """
    warnings: list[str] = []
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            fields = reader.fieldnames or []
            if policy.symbol_field not in fields or policy.rank_field not in fields:
                raise EvidenceInputError("gene ranking lacks the policy's symbol or rank field")
            rows = list(reader)
    except (OSError, csv.Error) as exc:
        raise EvidenceInputError(f"cannot read gene ranking: {exc}") from exc
    best: dict[str, dict[str, Any]] = {}
    for row in rows:
        symbol = (row.get(policy.symbol_field) or "").strip()
        if not symbol or symbol == "NA":
            warnings.append("gene ranking row without a gene symbol was not selectable")
            continue
        if not _TARGET_ID.fullmatch(symbol):
            warnings.append(f"gene symbol {symbol!r} is not a governed target identifier")
            continue
        try:
            rank = int(str(row[policy.rank_field]).strip())
        except (TypeError, ValueError) as exc:
            raise EvidenceInputError(f"non-integer gene rank for {symbol!r}") from exc
        if rank < 1:
            raise EvidenceInputError(f"gene rank for {symbol!r} must be >= 1")
        if symbol not in best or rank < best[symbol]["tool_rank"]:
            best[symbol] = {"gene": symbol, "gene_id": (row.get("gene_id") or "").strip() or None,
                            "tool_rank": rank, "evidence_tier": (row.get("evidence_tier") or "").strip() or None}
    ordered = sorted(best.values(), key=lambda item: (item["tool_rank"], item["gene"]))
    return ordered, warnings


def gene_reference_biotypes(result: PostGWASResultV1) -> tuple[dict[str, str] | None, str | None]:
    """gene_id -> biotype from the post-GWAS result's checksummed gene reference, or (None, why not)."""
    refs = [a for ref in result.annotation_references for a in ref.artifacts if a.role == "gene_reference"]
    if not refs:
        return None, "post-GWAS result records no gene reference"
    if len(refs) > 1:
        raise EvidenceInputError("post-GWAS result records more than one gene reference")
    path = verify_artifact(refs[0])
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if "biotype" not in (reader.fieldnames or []) or "gene_id" not in (reader.fieldnames or []):
            return None, f"gene reference {refs[0].artifact_id} has no gene_id/biotype columns"
        biotypes: dict[str, str] = {}
        for row in reader:
            if row["gene_id"] in biotypes:
                raise EvidenceInputError(f"duplicate gene_id {row['gene_id']!r} in the gene reference")
            biotypes[row["gene_id"]] = row["biotype"]
    return biotypes, None


class ToolExecutor:
    def __init__(
        self,
        *,
        tools: SupervisorTools,
        inputs: SupervisorRunInputsV1,
        policy: SupervisorPolicyV1,
        run_dir: Path,
        now: Callable[[], datetime],
    ) -> None:
        self._tools = tools
        self._inputs = inputs
        self._policy = policy
        self._run_dir = run_dir
        self._now = now
        self._handlers = {
            AgentActionName.RESOLVE_BUILD: self._resolve_build,
            AgentActionName.HARMONISE: self._harmonise,
            AgentActionName.VALIDATE_HARMONISATION: self._validate_harmonisation,
            AgentActionName.RUN_POST_GWAS: self._run_post_gwas,
            AgentActionName.SEARCH_LITERATURE: self._search_literature,
            AgentActionName.GENERATE_REPORT: self._generate_report,
        }

    # -- dispatch -------------------------------------------------------------------------------
    def execute(self, state: SupervisorStateV1, action: AgentActionV1) -> ExecutionResult:
        handler = self._handlers.get(action.action)
        if handler is None:
            raise SupervisorIntegrityError(f"{action.action} has no registered tool dispatch")
        attempt = 1 + sum(1 for item in state.actions if item.action == action.action)
        output = self._run_dir / "outputs" / f"{state.step + 1:03d}-{action.action.value.lower()}-attempt-{attempt}"
        output.mkdir(parents=True, exist_ok=False)
        started = self._now()
        draft = _Draft()
        status = ObservationStatus.SUCCEEDED
        errors: list[str] = []
        retryable = False
        terminal: TerminalReason | None = None
        stage_result_needed = True
        try:
            handler(state, action, output, attempt, draft)
        except _ValidationFailure as failure:
            draft.gate, draft.rule_id, draft.reason = StageGateStatus.STOP, failure.rule_id, str(failure)
        except SupervisorIntegrityError as exc:
            status, errors, terminal, stage_result_needed = ObservationStatus.FAILED, [str(exc)], \
                TerminalReason.INTEGRITY_FAILURE, False
        except HarmonisationEscalationError as exc:
            draft.gate, draft.gate_key = StageGateStatus.HUMAN_REVIEW, ReviewGate.HARMONISATION_ESCALATION
            draft.rule_id, draft.reason = "HARMONISATION_ESCALATION", str(exc)
            draft.structured["escalation"] = exc.escalation
        except GATE_ERRORS as exc:
            draft.gate, draft.rule_id, draft.reason = StageGateStatus.STOP, f"TOOL_GATE:{type(exc).__name__}", str(exc)
        except RETRYABLE_ERRORS as exc:
            status, errors, retryable, stage_result_needed = ObservationStatus.FAILED, \
                [f"{type(exc).__name__}: {exc}"], True, False
        except TOOL_ERRORS as exc:
            status, errors, stage_result_needed = ObservationStatus.FAILED, [f"{type(exc).__name__}: {exc}"], False
            terminal = TerminalReason.TOOL_FAILURE
        if status == ObservationStatus.SUCCEEDED:
            status = {
                StageGateStatus.PASSED: ObservationStatus.SUCCEEDED,
                StageGateStatus.HUMAN_REVIEW: ObservationStatus.NEEDS_HUMAN_REVIEW,
                StageGateStatus.STOP: ObservationStatus.BLOCKED,
            }[draft.gate]
        finished = self._now()
        mode_key = TOOL_MODE_KEY.get(action.action)
        if mode_key is not None:
            draft.structured["execution_mode"] = getattr(self._tools.execution_modes, mode_key).value
        produced = tuple(draft.produced) if status != ObservationStatus.FAILED else ()
        observation = AgentObservationV1(
            observation_id=f"{action.action_id}:observation",
            run_id=state.run_id,
            action_id=action.action_id,
            status=status,
            tool=draft.tool,
            output_contract=draft.output_contract,
            output_artifacts=[ref for _, ref in produced],
            structured_result=draft.structured,
            warnings=draft.warnings,
            errors=errors or ([draft.reason] if draft.gate != StageGateStatus.PASSED else []),
            retryable=retryable,
            started_at=started,
            finished_at=finished,
            provenance=ProvenanceLinkV1(
                run_id=state.run_id, action_id=action.action_id, tool=draft.tool,
                input_artifact_ids=list(action.input_artifact_ids), recorded_at=finished,
            ),
        )
        stage_result = None
        if stage_result_needed:
            stage_result = StageResultV1(
                action=action.action, observation_id=observation.observation_id, gate=draft.gate,
                gate_key=draft.gate_key, rule_id=draft.rule_id, reason=draft.reason,
                artifact_ids=[ref.artifact_id for _, ref in produced]
                + ([] if draft.gate == StageGateStatus.PASSED else list(draft.structured.get("gate_artifact_ids", []))),
            )
        return ExecutionResult(
            observation=observation, dispatched_tool=DISPATCH[action.action], tool_identity=draft.tool,
            produced=produced, stage_result=stage_result, terminal_reason=terminal,
            review_reason=draft.review_reason, warnings=tuple(draft.warnings),
        )

    def _role(self, state: SupervisorStateV1, role: str) -> ArtifactRefV1:
        artifact_id = state.current_roles.get(role)
        if artifact_id is None:
            raise SupervisorIntegrityError(f"required artifact role {role!r} is not registered")
        return state.artifacts[artifact_id]

    # -- RESOLVE_BUILD -> BuildResolverPort ----------------------------------------------------
    def _resolve_build(self, state, action, output: Path, attempt: int, draft: _Draft) -> None:
        summary = self._role(state, "summary_statistics")
        summary_path = verify_artifact(summary)
        metadata_path = None
        if "build_metadata" in state.current_roles:
            metadata_path = verify_artifact(self._role(state, "build_metadata"))
        request = BuildResolverRequestV1(
            run_id=state.run_id,
            resolution_id=f"{state.run_id}:build:{attempt}",
            summary_path=summary_path,
            metadata_path=metadata_path,
            grch37_reference=self._inputs.grch37_reference,
            grch38_reference=self._inputs.grch38_reference,
            options=self._inputs.build_resolver_options,
            gate_policy=self._inputs.build_gate_policy,
        )
        try:
            resolution = self._tools.build_resolver.resolve(request)
        except InputMutationError as exc:
            raise SupervisorIntegrityError(str(exc)) from exc
        if resolution.input_artifact.sha256 != summary.sha256:
            raise SupervisorIntegrityError("build resolution does not identify the exact summary-statistics SHA256")
        ref = write_contract(resolution, output / "build_resolution.json",
                             artifact_id=f"{state.run_id}:build-resolution:{attempt}", role="build_resolution")
        draft.produced.append(("build_resolution", ref))
        draft.tool = resolution.provenance.tool or _hub_tool("BuildResolverPort")
        draft.output_contract = "BuildResolutionV1"
        gate = evaluate_build_gate(resolution)
        draft.structured = {
            "status": resolution.status.value,
            "genome_build": resolution.genome_build.value if resolution.genome_build else None,
            "confidence": resolution.confidence.value,
            "gate_decision": resolution.gate_decision.value,
            "gate_outcome": gate.outcome.value,
        }
        draft.warnings = list(resolution.warnings)
        if gate.outcome == BuildGateOutcome.HUMAN_REVIEW_REQUIRED:
            draft.gate, draft.gate_key = StageGateStatus.HUMAN_REVIEW, ReviewGate.BUILD_GATE
            draft.rule_id, draft.reason = "BUILD_GATE_REVIEW", gate.reason
            draft.review_reason = gate.review_request.reason if gate.review_request else None
        elif gate.outcome == BuildGateOutcome.STOP:
            draft.gate, draft.rule_id, draft.reason = StageGateStatus.STOP, "BUILD_GATE_STOP", gate.reason
        elif resolution.status != BuildResolutionStatus.RESOLVED or resolution.genome_build != GenomeBuild.GRCH37:
            draft.gate, draft.rule_id = StageGateStatus.STOP, "BUILD_TARGET_NOT_GRCH37"
            draft.reason = "only RESOLVED + PROCEED + GRCh37 may reach the validated harmoniser"
        else:
            draft.rule_id, draft.reason = "BUILD_GATE_PROCEED", gate.reason

    # -- HARMONISE -> HarmonisationPort --------------------------------------------------------
    def _harmonise(self, state, action, output: Path, attempt: int, draft: _Draft) -> None:
        summary = self._role(state, "summary_statistics")
        summary_path = verify_artifact(summary)
        resolution = load_contract(self._role(state, "build_resolution"), BuildResolutionV1)
        if not (
            resolution.status == BuildResolutionStatus.RESOLVED
            and resolution.gate_decision == GateDecision.PROCEED
            and resolution.genome_build == GenomeBuild.GRCH37
            and resolution.input_artifact.sha256 == summary.sha256
        ):
            raise HarmonisationGateError("only RESOLVED + PROCEED + GRCh37 with the exact input SHA256 may be harmonised")
        harm = self._inputs.harmonisation
        prefix = f"{state.run_id}-canonical-grch37-a{attempt}"
        harmonisation_dir = output / "harmonisation"
        request = HarmonisationRequestV1(
            run_id=state.run_id,
            harmonisation_id=f"{state.run_id}:harmonisation:{attempt}",
            input_path=summary_path,
            build_resolution=resolution,
            mapping_path=harm.mapping_path,
            study_config_path=harm.study_config_path,
            qc_profile_path=harm.qc_profile_path,
            reference_bundle_path=harm.reference_bundle_path,
            references=harm.references,
            output_dir=harmonisation_dir,
            output_prefix=prefix,
            palindrome_eaf_rule=harm.palindrome_eaf_rule,
        )
        manifest = self._tools.harmonisation.harmonise(request)
        if (
            manifest.status != ResultStatus.SUCCEEDED
            or manifest.canonical_output is None
            or manifest.analysis_ready_output is None
        ):
            raise HarmonisationArtifactError("harmonisation did not return SUCCEEDED full and analysis-ready artifacts")
        manifest_ref = write_contract(manifest, output / "harmonisation_manifest.json",
                                      artifact_id=f"{state.run_id}:harmonisation-manifest:{attempt}",
                                      role="harmonisation_manifest")
        full = manifest.canonical_output.data_artifact
        ready = manifest.analysis_ready_output.data_artifact
        verify_artifact(full)
        verify_artifact(ready)
        qc_path = harmonisation_dir / f"{prefix}.qc_metrics.json"
        if not qc_path.is_file():
            raise HarmonisationArtifactError("harmoniser QC metrics (DL-003/DL-005 gates) are missing")
        qc_ref = artifact_ref(qc_path, artifact_id=f"{state.run_id}:harmonisation-qc:{attempt}",
                              role="harmonisation_qc_metrics")
        draft.produced += [
            ("harmonisation_manifest", manifest_ref), ("full_harmonisation", full),
            ("analysis_ready", ready), ("harmonisation_qc_metrics", qc_ref),
        ]
        draft.tool, draft.output_contract = manifest.tool, "HarmonisationManifestV1"
        draft.warnings = list(manifest.warnings)
        draft.structured = {
            "full_rows": manifest.canonical_output.row_count,
            "analysis_ready_rows": manifest.analysis_ready_output.row_count,
        }
        draft.rule_id, draft.reason = "HARMONISATION_COMPLETED", "harmonisation produced H1 and H2; gates are applied by VALIDATE_HARMONISATION"

    # -- VALIDATE_HARMONISATION -> deterministic H1/H2 validation + existing gates ------------
    def _validate_harmonisation(self, state, action, output: Path, attempt: int, draft: _Draft) -> None:
        draft.tool = _hub_tool("gwas_agentic_ai.supervisor.validate_harmonisation")
        draft.output_contract = "StageResultV1"
        manifest_ref = self._role(state, "harmonisation_manifest")
        full_ref = self._role(state, "full_harmonisation")
        ready_ref = self._role(state, "analysis_ready")
        qc_ref = self._role(state, "harmonisation_qc_metrics")
        gate_ids = [manifest_ref.artifact_id, full_ref.artifact_id, ready_ref.artifact_id, qc_ref.artifact_id]
        draft.structured["gate_artifact_ids"] = gate_ids
        manifest = load_contract(manifest_ref, HarmonisationManifestV1)
        resolution = load_contract(self._role(state, "build_resolution"), BuildResolutionV1)
        full_path, ready_path, qc_path = verify_artifact(full_ref), verify_artifact(ready_ref), verify_artifact(qc_ref)
        full, ready = manifest.canonical_output, manifest.analysis_ready_output
        if manifest.status != ResultStatus.SUCCEEDED or full is None or ready is None:
            raise _ValidationFailure("H1_H2_PRESENT", "manifest lacks a SUCCEEDED H1/H2 pair")
        if manifest.build_resolution != resolution:
            raise _ValidationFailure("BUILD_LINEAGE", "harmonisation manifest build contract differs from the governing build")
        if full.artifact_role != CanonicalArtifactRole.FULL_HARMONISATION:
            raise _ValidationFailure("H1_ROLE", "H1 is not a FULL_HARMONISATION artifact")
        if ready.artifact_role != CanonicalArtifactRole.ANALYSIS_READY:
            raise _ValidationFailure("H2_ROLE", "H2 is not an ANALYSIS_READY artifact")
        if full.data_artifact != full_ref or ready.data_artifact != ready_ref:
            raise _ValidationFailure("ARTIFACT_IDENTITY", "manifest H1/H2 identities differ from the registered artifacts")
        lineage = ready.analysis_ready_lineage
        if lineage is None or lineage.parent_full_artifact != full_ref:
            raise _ValidationFailure("H1_H2_LINEAGE", "H2 parent does not identify H1 by ID and SHA256")
        if (lineage.filtering_policy_id, lineage.filtering_policy_version) != (
            FILTERING_POLICY_ID, FILTERING_POLICY_VERSION
        ):
            raise _ValidationFailure("FILTERING_PROVENANCE", "H2 filtering policy is not the governed deterministic policy")
        try:
            validate_analysis_ready_lineage(
                full_path=full_path, analysis_ready_path=ready_path,
                full_contract=full, analysis_ready_contract=ready,
            )
        except PostGWASInputError as exc:
            raise _ValidationFailure("H1_H2_LINEAGE", str(exc)) from exc
        try:
            drop_gate = read_qc_gate(qc_path, "drop_gate")
            mismatch_gate = read_qc_gate(qc_path, "reference_mismatch_gate")
        except HarmonisationArtifactError as exc:
            raise _ValidationFailure("QC_GATES_MISSING", str(exc)) from exc
        draft.structured.update({
            "h1_rows": full.row_count, "h2_rows": ready.row_count,
            "excluded_rows": lineage.excluded_row_count, "review_rows": lineage.review_row_count,
            "filtering_policy": f"{lineage.filtering_policy_id}@{lineage.filtering_policy_version}",
            "drop_gate": drop_gate, "reference_mismatch_gate": mismatch_gate,
        })
        draft.produced = []
        gates = (("reference_mismatch_gate", "DL-005", mismatch_gate, ReviewGate.HARMONISATION_REFERENCE_MISMATCH_GATE),
                 ("drop_gate", "DL-003", drop_gate, ReviewGate.HARMONISATION_DROP_GATE))
        checks = {name: qc_gate_consistency(gate, name) for name, _, gate, _ in gates}
        draft.structured["gate_consistency"] = checks
        unreliable = [(status, label, name, key) for status in ("INCONSISTENT", "UNCHECKABLE")
                      for name, label, _, key in gates if checks[name]["status"] == status]
        if unreliable:
            status, label, name, key = unreliable[0]
            draft.gate, draft.gate_key = StageGateStatus.HUMAN_REVIEW, key
            draft.rule_id = f"QC_GATE_{status}"
            draft.reason = f"{label} {name} verdict is {status.lower()}: {checks[name]['detail']}"
        elif mismatch_gate["requires_review"]:
            draft.gate, draft.gate_key = StageGateStatus.HUMAN_REVIEW, ReviewGate.HARMONISATION_REFERENCE_MISMATCH_GATE
            draft.rule_id, draft.reason = "DL-005_SNV_MISMATCH_GATE", "excluded SNV reference mismatches exceed the DL-005 threshold"
        elif drop_gate["requires_review"]:
            draft.gate, draft.gate_key = StageGateStatus.HUMAN_REVIEW, ReviewGate.HARMONISATION_DROP_GATE
            draft.rule_id, draft.reason = "DL-003_DROP_GATE", "excluded-variant fraction exceeds the DL-003 threshold"
        else:
            draft.rule_id, draft.reason = "H1_H2_VALIDATED", "H1/H2 identity, lineage, filtering provenance and DL-003/DL-005 gates passed"

    # -- RUN_POST_GWAS -> PostGWASPort ---------------------------------------------------------
    def _run_post_gwas(self, state, action, output: Path, attempt: int, draft: _Draft) -> None:
        manifest_ref = self._role(state, "harmonisation_manifest")
        build_ref = self._role(state, "build_resolution")
        ready_path = verify_artifact(self._role(state, "analysis_ready"))
        verify_artifact(self._role(state, "full_harmonisation"))
        request = PostGWASRequestV1(
            run_id=state.run_id,
            analysis_id=f"{state.run_id}:postgwas:{attempt}",
            analysis_ready_artifact_path=ready_path,
            harmonisation_manifest=load_contract(manifest_ref, HarmonisationManifestV1),
            harmonisation_manifest_artifact=manifest_ref,
            build_resolution=load_contract(build_ref, BuildResolutionV1),
            build_resolution_artifact=build_ref,
            configuration=self._inputs.postgwas.configuration,
            references=self._inputs.postgwas.references,
            output_dir=output / "postgwas",
        )
        execution = self._tools.postgwas.run(request)
        result = execution.result
        if result.status != ResultStatus.SUCCEEDED:
            raise PostGWASArtifactError(f"post-GWAS result status is {result.status}")
        result_ref = write_contract(result, output / "postgwas_result.json",
                                    artifact_id=f"{state.run_id}:postgwas-result:{attempt}", role="postgwas_result")
        draft.produced.append(("postgwas_result", result_ref))
        for role, ref in (
            ("postgwas_loci", result.loci_artifact),
            ("variant_annotations", result.variant_annotations_artifact),
            ("gene_evidence", result.gene_evidence_artifact),
            ("gene_ranking", result.gene_ranking_artifact),
        ):
            if ref is not None:
                verify_artifact(ref)
                draft.produced.append((role, ref))
        draft.tool = result.tools[0] if result.tools else _hub_tool("PostGWASPort")
        draft.output_contract = "PostGWASResultV1"
        draft.warnings = list(result.warnings)
        draft.structured = {
            "operations_completed": [item.value for item in result.operations_completed],
            "limitations": list(result.limitations),
        }
        draft.rule_id, draft.reason = "POST_GWAS_COMPLETED", "deterministic post-GWAS completed and outputs verified"

    # -- SEARCH_LITERATURE -> EvidencePort -----------------------------------------------------
    def _search_literature(self, state, action, output: Path, attempt: int, draft: _Draft) -> None:
        result_ref = self._role(state, "postgwas_result")
        result = load_contract(result_ref, PostGWASResultV1)
        ranking_ref = self._role(state, "gene_ranking")
        if result.gene_ranking_artifact != ranking_ref:
            raise SupervisorIntegrityError("gene ranking artifact is not the post-GWAS result's ranking output")
        ranking_path = verify_artifact(ranking_ref)
        target_policy = self._policy.evidence_targets
        ordered, selection_warnings = rank_evidence_candidates(ranking_path, target_policy)
        selected, preference = ordered[: target_policy.top_n], None
        if target_policy.preferred_biotype:
            biotypes, unavailable = gene_reference_biotypes(result)
            selected, preference, extra = apply_biotype_preference(ordered, target_policy, biotypes, unavailable)
            selection_warnings += extra
        draft.tool = _hub_tool("EvidencePort")
        draft.output_contract = "EvidenceBundleV2"
        draft.warnings = list(selection_warnings)
        draft.structured = {
            "selection_policy": f"{target_policy.policy_id}@{target_policy.policy_version}",
            "top_n": target_policy.top_n,
            "ranking_artifact_sha256": ranking_ref.sha256,
            "selected_targets": [{"rank": index, **target} for index, target in enumerate(selected, 1)],
            "biotype_preference": preference,
        }
        if not selected:
            draft.warnings.append("no selectable ranked genes; literature retrieval was not performed")
            draft.rule_id, draft.reason = "NO_EVIDENCE_TARGETS", "no lineage-valid ranked gene was selectable"
            return
        request = EvidenceRequestV1(
            request_id=f"{state.run_id}-evidence-{attempt}",
            originating_analysis_id=result.analysis_id,
            postgwas_result=result,
            postgwas_result_artifact=result_ref,
            targets=[
                EvidenceTargetV1(
                    target_id=f"gene-{target['gene']}",
                    target_type=EvidenceTargetType.GENE,
                    target_identifier=target["gene"],
                    phenotype=self._inputs.evidence_phenotype,
                    analysis_context=f"deterministic gene prioritisation rank {target['tool_rank']}",
                    original_query=target_policy.query_template.format(
                        gene=target["gene"], phenotype=self._inputs.evidence_phenotype
                    ),
                    source_artifact=ranking_ref,
                    source_field=target_policy.symbol_field,
                )
                for target in selected
            ],
            requested_sources=[EvidenceSource.PUBMED, EvidenceSource.EUROPE_PMC],
            query_policy=EvidenceQueryPolicyV1(
                policy_id=target_policy.policy_id,
                policy_version=target_policy.policy_version,
                max_results_per_source=target_policy.max_results_per_source,
                expansion_method=QueryExpansionMethod.DETERMINISTIC_RULES,
                cache_enabled=False,
            ),
            provenance=ProvenanceLinkV1(run_id=state.run_id, action_id=action.action_id, recorded_at=self._now()),
        )
        execution = self._tools.evidence.retrieve(request, output_dir=output / "evidence")
        for role, ref in (
            ("evidence_request", execution.request_artifact),
            ("evidence_bundle", execution.bundle_artifact),
            ("evidence_integration_manifest", execution.integration_manifest_artifact),
        ):
            verify_artifact(ref)
            draft.produced.append((role, ref))
        if execution.bundle.retrieval_tools:
            draft.tool = execution.bundle.retrieval_tools[0]
        draft.warnings += list(execution.bundle.warnings)
        draft.structured.update({
            "query_records": len(execution.bundle.query_records),
            "unique_evidence_items": len(execution.bundle.evidence_items),
            "llm_processing_location": execution.bundle.llm_processing_location.value,
        })
        draft.rule_id, draft.reason = "EVIDENCE_RETRIEVED", "governed literature retrieval completed (retrieval only)"

    # -- GENERATE_REPORT -> deterministic report -----------------------------------------------
    def _generate_report(self, state, action, output: Path, attempt: int, draft: _Draft) -> None:
        report = build_report(state, kind="GENERATE_REPORT", generated_at=self._now(), run_dir=self._run_dir)
        report_ref = write_contract(report, output / "supervisor_report.json",
                                    artifact_id=f"{state.run_id}:report:{attempt}", role="supervisor_report")
        markdown = output / "supervisor_report.md"
        markdown.write_text(render_markdown(report), encoding="utf-8")
        markdown_ref = artifact_ref(markdown, artifact_id=f"{state.run_id}:report-md:{attempt}",
                                    role="supervisor_report_markdown")
        html = output / "supervisor_report.html"
        html.write_text(render_html(report), encoding="utf-8")
        html_ref = artifact_ref(html, artifact_id=f"{state.run_id}:report-html:{attempt}",
                                role="supervisor_report_html")
        draft.produced += [("supervisor_report", report_ref), ("supervisor_report_markdown", markdown_ref),
                           ("supervisor_report_html", html_ref)]
        draft.tool = _hub_tool("gwas_agentic_ai.supervisor.report")
        draft.output_contract = "SupervisorReportV1"
        draft.rule_id, draft.reason = "REPORT_GENERATED", "deterministic report assembled from contracts"
