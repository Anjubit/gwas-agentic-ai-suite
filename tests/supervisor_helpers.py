"""Controlled fixtures for Supervisor orchestration tests (not biological validation).

Fake ports implement the real typed interfaces with synthetic artifacts. Evidence retrieval uses the real
AuthoritativeEvidenceAdapter against the existing fake litagent CLI, so post-GWAS target lineage is
validated by production code.
"""

from __future__ import annotations

import gzip
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ProvenanceLinkV1, ReferenceIdentityV1, ToolIdentityV1
from gwas_agentic_ai.contracts.build import BuildConfidence, BuildResolutionStatus, BuildResolutionV1
from gwas_agentic_ai.contracts.enums import EffectMeasure, GateDecision, GenomeBuild, ResultStatus
from gwas_agentic_ai.contracts.execution import ResultManifestV1
from gwas_agentic_ai.contracts.harmonisation import HarmonisationManifestV1
from gwas_agentic_ai.contracts.postgwas import PostGWASOperation, PostGWASResultV1
from gwas_agentic_ai.contracts.sumstats import (
    AnalysisReadyLineageV1,
    CanonicalArtifactRole,
    CanonicalSumstatsV1,
)
from gwas_agentic_ai.contracts.supervisor import ExecutionMode, SupervisorPolicyV1, ToolExecutionModesV1
from gwas_agentic_ai.llm.scripted import CONTEXT_PREFIX, ScriptedProvider
from gwas_agentic_ai.llm.provider import StructuredGenerationRequestV1, StructuredGenerationResultV1, parse_structured_text
from gwas_agentic_ai.provenance.run_store import RunStore
from gwas_agentic_ai.supervisor import (
    HarmonisationInputsV1,
    PostGWASInputsV1,
    Supervisor,
    SupervisorRunInputsV1,
    SupervisorTools,
    load_policy,
)
from gwas_agentic_ai.supervisor.artifacts import artifact_ref
from gwas_agentic_ai.tools.build_resolver.interface import BuildGatePolicyV1, BuildResolverOptionsV1
from gwas_agentic_ai.tools.evidence import AuthoritativeEvidenceAdapter
from gwas_agentic_ai.tools.harmonisation.analysis_ready import (
    FILTERING_POLICY_ID,
    FILTERING_POLICY_VERSION,
    write_analysis_ready_artifact,
)
from gwas_agentic_ai.tools.harmonisation.errors import HarmonisationEscalationError, HarmonisationExecutionError
from gwas_agentic_ai.tools.postgwas.interface import PostGWASExecutionV1
from tests.evidence_helpers import make_fake_litagent
from tests.postgwas_helpers import HEADER

REPO = Path(__file__).resolve().parents[1]
POLICY_PATH = REPO / "configs" / "supervisor_policy.yaml"
RUN_ID = "sup-run"
FIXTURE_MODES = ToolExecutionModesV1(build_resolver=ExecutionMode.FIXTURE, harmonisation=ExecutionMode.FIXTURE,
                                     postgwas=ExecutionMode.FIXTURE, evidence=ExecutionMode.FIXTURE)
PIPELINE = [
    "RESOLVE_BUILD", "HARMONISE", "VALIDATE_HARMONISATION", "RUN_POST_GWAS",
    "SEARCH_LITERATURE", "GENERATE_REPORT",
]
ROWS = [
    ["row-1", "rs1", "rs1", "rs1", "input", "false", "1", "100", "G", "A", "A", "G", "1e-9", "GRCh37", "true", "NA"],
    ["row-2", "rs2", "rs2", "rs2", "input", "false", "1", "150", "T", "C", "C", "T", "1e-6", "GRCh37", "true", "NA"],
    ["row-3", "rs3", "rs3", "rs3", "input", "false", "1", "900", "A", "G", "A", "G", "0.5", "GRCh37", "false", "NA"],
]


def now() -> datetime:
    return datetime(2026, 10, 1, 12, 0, tzinfo=UTC)


def policy(**updates: Any) -> SupervisorPolicyV1:
    base = load_policy(POLICY_PATH)
    return SupervisorPolicyV1.model_validate({**base.model_dump(mode="python"), **updates}) if updates else base


class FakeBuildResolver:
    """Returns scripted build outcomes in order (last one repeats); records requests."""

    def __init__(self, outcomes: list[str] | None = None) -> None:
        self.outcomes = list(outcomes or ["RESOLVED"])
        self.requests = []

    def resolve(self, request):
        self.requests.append(request)
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if outcome == "RAISE_MUTATION":
            from gwas_agentic_ai.tools.build_resolver.errors import InputMutationError
            raise InputMutationError("input changed during resolution")
        if outcome == "RAISE_INPUT":
            from gwas_agentic_ai.tools.build_resolver.errors import ResolverInputError
            raise ResolverInputError("summary statistics cannot be represented safely")
        summary = artifact_ref(request.summary_path, artifact_id="summary-1", role="summary_statistics")
        if outcome == "WRONG_INPUT_HASH":
            summary = summary.model_copy(update={"sha256": "0" * 64})
            outcome = "RESOLVED"
        status, build, confidence, gate = {
            "RESOLVED": (BuildResolutionStatus.RESOLVED, GenomeBuild.GRCH37, BuildConfidence.HIGH, GateDecision.PROCEED),
            "GRCH38": (BuildResolutionStatus.RESOLVED, GenomeBuild.GRCH38, BuildConfidence.HIGH, GateDecision.PROCEED),
            "AMBIGUOUS": (BuildResolutionStatus.AMBIGUOUS, None, BuildConfidence.LOW, GateDecision.HUMAN_REVIEW),
            "UNKNOWN": (BuildResolutionStatus.UNKNOWN, None, BuildConfidence.LOW, GateDecision.HUMAN_REVIEW),
            "UNSUPPORTED": (BuildResolutionStatus.UNSUPPORTED, None, BuildConfidence.NOT_APPLICABLE, GateDecision.STOP),
        }[outcome]
        return BuildResolutionV1(
            resolution_id=request.resolution_id, input_artifact=summary, status=status, genome_build=build,
            confidence=confidence, method="fixture", gate_decision=gate,
            provenance=ProvenanceLinkV1(run_id=request.run_id, tool=ToolIdentityV1(name="fake-build", version="1"),
                                        recorded_at=now()),
        )


# The pre-fix default fixture gate: requires_review=false although 0.33 > 0.05 (kept only to test that a verdict
# contradicted by its own numbers fails closed).
INCONSISTENT_DROP_GATE = {"requires_review": False, "excluded_fraction": 0.33, "max_excluded_fraction": 0.05}
UNCHECKABLE_DROP_GATE = {"requires_review": False, "max_excluded_fraction": 0.05}


class FakeHarmoniser:
    """Writes QC gates whose verdict matches their numbers (1 of 3 rows excluded), unless `qc_gates` overrides one."""

    def __init__(self, *, drop_review=False, mismatch_review=False, fail_times=0, escalate=False,
                 qc_gates: dict[str, dict] | None = None) -> None:
        self.drop_review, self.mismatch_review = drop_review, mismatch_review
        self.fail_times, self.escalate = fail_times, escalate
        self.qc_gates = qc_gates or {}
        self.requests = []

    def gate_details(self) -> dict[str, dict]:
        drop = {"requires_review": self.drop_review, "total_rows": len(ROWS), "excluded_rows": 1,
                "excluded_fraction": 1 / len(ROWS), "max_excluded_fraction": 0.05 if self.drop_review else 0.5}
        mismatch = {"requires_review": self.mismatch_review,
                    "snv_reference_mismatch_fraction": 0.02 if self.mismatch_review else 0.0, "max_fraction": 0.01}
        return {"drop_gate": drop, "reference_mismatch_gate": mismatch, **self.qc_gates}

    def harmonise(self, request) -> HarmonisationManifestV1:
        self.requests.append(request)
        if self.escalate:
            raise HarmonisationEscalationError("p-value scale contradicts declared semantics", {"column": "p"})
        if self.fail_times > 0:
            self.fail_times -= 1
            raise HarmonisationExecutionError("transient harmoniser failure")
        out = request.output_dir
        out.mkdir(parents=True, exist_ok=False)
        full_path = out / f"{request.output_prefix}.harmonized.tsv.gz"
        with gzip.open(full_path, "wt", encoding="utf-8", newline="") as handle:
            handle.write("\t".join(HEADER) + "\n" + "".join("\t".join(row) + "\n" for row in ROWS))
        ready_path = out / f"{request.output_prefix}.filtered.tsv.gz"
        ready, excluded, review = write_analysis_ready_artifact(
            output_path=ready_path, columns=HEADER, full_rows=[dict(zip(HEADER, row)) for row in ROWS])
        (out / f"{request.output_prefix}.qc_metrics.json").write_text(json.dumps({"stages": [
            {"stage": name, "details": details} for name, details in self.gate_details().items()
        ]}), encoding="utf-8")
        prov = ProvenanceLinkV1(run_id=request.run_id, recorded_at=now())
        source = artifact_ref(request.input_path, artifact_id="summary-1", role="summary_statistics")
        full_ref = artifact_ref(full_path, artifact_id=f"{request.harmonisation_id}:full", role="full_canonical")
        ready_ref = artifact_ref(ready_path, artifact_id=f"{request.harmonisation_id}:analysis-ready",
                                 role="analysis_ready_canonical_sumstats")
        common = dict(format="tsv.gz", columns=HEADER, genome_build=GenomeBuild.GRCH37,
                      effect_measure=EffectMeasure.BETA, provenance=prov)
        full = CanonicalSumstatsV1(dataset_id=request.harmonisation_id, data_artifact=full_ref, row_count=len(ROWS),
                                   source_artifacts=[source], included_rows=ready, excluded_rows=excluded,
                                   review_rows=review, **common)
        analysis = CanonicalSumstatsV1(
            dataset_id=f"{request.harmonisation_id}:analysis-ready", artifact_role=CanonicalArtifactRole.ANALYSIS_READY,
            data_artifact=ready_ref, row_count=ready, source_artifacts=[full_ref], included_rows=ready,
            excluded_rows=0, review_rows=0,
            analysis_ready_lineage=AnalysisReadyLineageV1(
                parent_full_artifact=full_ref, filtering_policy_id=FILTERING_POLICY_ID,
                filtering_policy_version=FILTERING_POLICY_VERSION, input_row_count=len(ROWS),
                analysis_ready_row_count=ready, excluded_row_count=excluded, review_row_count=review),
            **common)
        return HarmonisationManifestV1(
            harmonisation_id=request.harmonisation_id, status=ResultStatus.SUCCEEDED, input_artifact=source,
            build_resolution=request.build_resolution, input_build=GenomeBuild.GRCH37, output_build=GenomeBuild.GRCH37,
            canonical_output=full, analysis_ready_output=analysis, tool=ToolIdentityV1(name="fake-harmoniser", version="1"),
            provenance=prov)


class FakePostGWAS:
    def __init__(self, genes: list[tuple[str, str, str]] | None = None, *, ranking: bool = True,
                 biotypes: dict[str, str] | None = None) -> None:
        # (gene_id, gene_symbol, rank) — the authoritative gwas-postgwas ranking columns.
        self.genes = genes if genes is not None else [("ENSG1", "GENE1", "1"), ("ENSG2", "GENE2", "2")]
        self.ranking = ranking
        self.biotypes = biotypes  # gene_id -> biotype: also record a checksummed gene reference
        self.requests = []

    def run(self, request) -> PostGWASExecutionV1:
        self.requests.append(request)
        out = request.output_dir
        out.mkdir(parents=True, exist_ok=False)
        ranking = out / "gene_ranking.tsv"
        ranking.write_text("gene_id\tgene_symbol\trank\tevidence_tier\n"
                           + "".join(f"{a}\t{b}\t{c}\ttier_fixture\n" for a, b, c in self.genes), encoding="utf-8")
        integration = out / "integration_manifest.json"
        integration.write_text("{}", encoding="utf-8")
        prov = ProvenanceLinkV1(run_id=request.run_id, recorded_at=now())
        ranking_ref = artifact_ref(ranking, artifact_id=f"{request.analysis_id}:gene-ranking", role="gene_ranking")
        annotation_references = []
        if self.biotypes is not None:
            genes = out / "genes.tsv"
            genes.write_text("gene_id\tgene_symbol\tbiotype\tchromosome\tstart\tend\n" + "".join(
                f"{gene_id}\t{gene_id}\t{biotype}\t1\t1\t2\n" for gene_id, biotype in self.biotypes.items()),
                encoding="utf-8")
            annotation_references.append(ReferenceIdentityV1(
                reference_id="fixture-genes", name="fixture genes", version="1", genome_build="GRCh37",
                artifacts=[artifact_ref(genes, artifact_id="fixture-genes:table", role="gene_reference")]))
        result = PostGWASResultV1(
            analysis_id=request.analysis_id, status=ResultStatus.SUCCEEDED,
            canonical_input=artifact_ref(request.analysis_ready_artifact_path, artifact_id="h2", role="analysis_ready"),
            genome_build=GenomeBuild.GRCH37, operations_requested=[PostGWASOperation.DETERMINISTIC_GENE_RANKING],
            operations_completed=[PostGWASOperation.DETERMINISTIC_GENE_RANKING],
            gene_ranking_artifact=ranking_ref if self.ranking else None,
            annotation_references=annotation_references,
            tools=[ToolIdentityV1(name="fake-postgwas", version="1")],
            limitations=["deterministic prioritisation, not causal inference"], provenance=prov)
        manifest = ResultManifestV1(result_id=request.analysis_id, job_spec_id=request.analysis_id,
                                    status=ResultStatus.SUCCEEDED, outputs=[ranking_ref], completed_at=now(),
                                    provenance=prov)
        return PostGWASExecutionV1(result=result, result_manifest=manifest, integration_manifest_path=integration)


def tools(tmp_path: Path, *, build=None, harmoniser=None, postgwas=None) -> SupervisorTools:
    index = 0
    while (tmp_path / f"tools-{index}").exists():
        index += 1
    tool_root = tmp_path / f"tools-{index}"
    tool_root.mkdir(parents=True)
    return SupervisorTools(
        build_resolver=build or FakeBuildResolver(),
        harmonisation=harmoniser or FakeHarmoniser(),
        postgwas=postgwas or FakePostGWAS(),
        evidence=AuthoritativeEvidenceAdapter(implementation_root=make_fake_litagent(tool_root),
                                              python_executable=sys.executable),
        execution_modes=FIXTURE_MODES,
    )


def inputs(tmp_path: Path, *, run_id: str = RUN_ID) -> SupervisorRunInputsV1:
    data = tmp_path / "inputs"
    data.mkdir(parents=True, exist_ok=True)
    summary = data / "summary.tsv"
    if not summary.exists():
        summary.write_text("SNP\tCHR\tBP\tA1\tA2\tP\nrs1\t1\t100\tG\tA\t1e-9\n", encoding="utf-8")
    placeholder = data / "placeholder.yaml"
    placeholder.write_text("fixture: true\n", encoding="utf-8")
    reference = ReferenceIdentityV1(reference_id="fixture-ref", name="fixture", version="1", genome_build="GRCh37")
    return SupervisorRunInputsV1(
        run_id=run_id,
        summary_statistics=artifact_ref(summary, artifact_id="summary-1", role="summary_statistics"),
        build_gate_policy=BuildGatePolicyV1(policy_id="high-only", proceed_confidences=frozenset({BuildConfidence.HIGH})),
        build_resolver_options=BuildResolverOptionsV1(validate_coordinates=False, infer_coordinates=False),
        harmonisation=HarmonisationInputsV1(mapping_path=placeholder, study_config_path=placeholder,
                                            qc_profile_path=placeholder, reference_bundle_path=placeholder,
                                            references=[reference]),
        postgwas=PostGWASInputsV1(configuration={"genome_build": "GRCh37"}, references=[reference]),
        evidence_phenotype="fixture disease",
    )


def start(tmp_path: Path, provider, *, tool_set: SupervisorTools | None = None, policy_obj=None,
          run_id: str = RUN_ID, store_root: Path | None = None) -> Supervisor:
    return Supervisor.start(
        store=RunStore(store_root or tmp_path / "results"), inputs=inputs(tmp_path, run_id=run_id),
        policy=policy_obj or policy(), provider=provider, tools=tool_set or tools(tmp_path), now=now,
    )


class ActionScript(ScriptedProvider):
    """Scripted provider whose entries name an action; artifact IDs are copied from the supplied context.

    Entries may also be raw strings, dicts, or ProviderErrorKind values (passed through unchanged).
    """

    def generate_structured(self, request: StructuredGenerationRequestV1) -> StructuredGenerationResultV1:
        if self._responses and isinstance(self._responses[0], tuple):
            self.requests.append(request)
            action, *extra = self._responses.pop(0)
            context = json.loads(request.user_prompt[len(CONTEXT_PREFIX):])
            proposal = {"action": action, "input_artifact_ids": context["action_inputs"].get(action, []),
                        "reason": f"scripted choice {action}"}
            if extra:
                proposal.update(extra[0])
            return parse_structured_text(json.dumps(proposal))
        return super().generate_structured(request)


def happy_script() -> list[tuple[str]]:
    return [(action,) for action in PIPELINE]


def actions_taken(supervisor: Supervisor) -> list[str]:
    return [item.action.value for item in supervisor.state.actions]


def metadata_artifact(tmp_path: Path, artifact_id: str = "build-metadata-1") -> ArtifactRefV1:
    path = tmp_path / "inputs" / f"{artifact_id}.yaml"
    path.write_text("genome_build: GRCh37\nsource: reviewed study documentation\n", encoding="utf-8")
    return artifact_ref(path, artifact_id=artifact_id, role="build_metadata")


def ref(artifact_id: str, digest: str = "a") -> ArtifactRefV1:
    """Unbacked artifact identity for pure state/router unit tests."""
    return ArtifactRefV1(artifact_id=artifact_id, role="r", uri=f"file:///fixture/{artifact_id}", sha256=digest * 64)


def base_state():
    from gwas_agentic_ai.supervisor.state import initial_state

    return initial_state(run_id="run", policy=policy(), policy_sha256="1" * 64, inputs_sha256="2" * 64,
                         inputs=[("summary_statistics", ref("summary-1"))], execution_modes=FIXTURE_MODES)


def decide(supervisor, decision, **overrides):
    """An external reviewer's decision bound to the current paused state."""
    from gwas_agentic_ai.contracts.supervisor import HumanReviewDecisionV1
    from gwas_agentic_ai.supervisor.state import state_sha256

    state = supervisor.state
    payload = {
        "decision_id": f"decision-{len(state.review_decisions) + 1}",
        "review_id": state.pending_review.request.review_id,
        "run_id": state.run_id,
        "decision": decision,
        "reviewer_id": "reviewer.alice",
        "decided_at": now(),
        "rationale": "reviewed",
        "paused_state_sha256": state_sha256(state),
        **overrides,
    }
    return HumanReviewDecisionV1.model_validate(payload)
