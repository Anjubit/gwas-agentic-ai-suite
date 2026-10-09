"""Governed build -> harmonise runs write everything to results/<run_id>/."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ProvenanceLinkV1, ReferenceIdentityV1
from gwas_agentic_ai.contracts.build import BuildConfidence, BuildResolutionStatus, BuildResolutionV1
from gwas_agentic_ai.contracts.enums import GateDecision, GenomeBuild
from gwas_agentic_ai.orchestration.pipeline import run_build_and_harmonise
from gwas_agentic_ai.provenance.run_store import RunStore
from gwas_agentic_ai.tools.build_resolver import BuildGatePolicyV1
from gwas_agentic_ai.tools.harmonisation import HarmonisationEscalationError

HIGH_ONLY = BuildGatePolicyV1(policy_id="high-only", proceed_confidences=frozenset({BuildConfidence.HIGH}))


def _resolution(summary: Path, gate: GateDecision, status=BuildResolutionStatus.RESOLVED, confidence=BuildConfidence.HIGH):
    return BuildResolutionV1(
        resolution_id="res", input_artifact=ArtifactRefV1(
            artifact_id="in", role="summary_statistics", uri=summary.resolve().as_uri(),
            sha256=hashlib.sha256(summary.read_bytes()).hexdigest()),
        status=status, genome_build=GenomeBuild.GRCH37 if status == BuildResolutionStatus.RESOLVED else None,
        confidence=confidence, method="test", gate_decision=gate,
        provenance=ProvenanceLinkV1(run_id="r", recorded_at=datetime.now(UTC)),
    )


class _Build:
    def __init__(self, resolution):
        self.resolution, self.requests = resolution, []

    def resolve(self, request):
        self.requests.append(request)
        return self.resolution


class _Harmonise:
    def __init__(self, error=None):
        self.error, self.requests = error, []

    def harmonise(self, request):
        self.requests.append(request)
        (request.output_dir / f"{request.output_prefix}.escalation.json").write_text('{"code": "X"}')
        raise self.error


def _common(tmp_path: Path) -> dict:
    summary = tmp_path / "input.tsv"
    summary.write_text("SNP\tCHR\tBP\nrs1\t1\t1\n", encoding="utf-8")
    config = tmp_path / "config.yaml"
    config.write_text("pvalue_scale: raw\n", encoding="utf-8")
    return dict(
        summary_path=summary, gate_policy=HIGH_ONLY, build_references=(None, None),
        mapping_path=config, study_config_path=config, qc_profile_path=config, reference_bundle_path=config,
        harmonisation_references=[ReferenceIdentityV1(reference_id="x", name="x", version="1", genome_build="GRCh37")],
    )


def test_review_gate_stops_before_harmonisation_and_is_recorded(tmp_path):
    store = RunStore(tmp_path / "results")
    kwargs = _common(tmp_path)
    harmoniser = _Harmonise()
    result = run_build_and_harmonise(
        run_id="review-run", store=store,
        build_port=_Build(_resolution(kwargs["summary_path"], GateDecision.HUMAN_REVIEW, confidence=BuildConfidence.LOW)),
        harmonisation_port=harmoniser, **kwargs,
    )
    assert result.status == "HUMAN_REVIEW_REQUIRED"
    assert harmoniser.requests == []
    manifest = json.loads((result.path / "manifest.json").read_text())
    assert manifest["provenance"]["build_gate"]["outcome"] == "HUMAN_REVIEW_REQUIRED"
    assert manifest["provenance"]["build_resolution"]["confidence"] == "LOW"
    assert store.verify("review-run") == []
    assert store.read_index()[-1]["status"] == "HUMAN_REVIEW_REQUIRED"


def test_escalation_is_recorded_with_its_payload(tmp_path):
    store = RunStore(tmp_path / "results")
    kwargs = _common(tmp_path)
    harmoniser = _Harmonise(HarmonisationEscalationError("scale", {"code": "PVALUE_OUT_OF_RANGE_FOR_RAW_SCALE"}))
    result = run_build_and_harmonise(
        run_id="escalated-run", store=store,
        build_port=_Build(_resolution(kwargs["summary_path"], GateDecision.PROCEED)),
        harmonisation_port=harmoniser, **kwargs,
    )
    assert result.status == "ESCALATED"
    assert harmoniser.requests[0].output_dir == result.path / "outputs" / "harmonisation"
    qc = json.loads((result.path / "qc_report.json").read_text())
    assert qc["escalation"]["code"] == "PVALUE_OUT_OF_RANGE_FOR_RAW_SCALE"
    assert (result.path / "outputs" / "harmonisation").is_dir()
    assert store.verify("escalated-run") == []


@pytest.mark.scientific_external
def test_real_howard_run_writes_a_complete_run_directory(tmp_path):
    required = ("GWAS_BUILD_HOWARD_INPUT", "GWAS_BUILD_AGENT_ROOT", "GWAS_HARMONISER_ROOT",
                "GWAS_HARMONISER_PYTHON", "GWAS_HARMONISATION_REFERENCE_ROOT")
    if not all(os.environ.get(name) for name in required):
        pytest.skip("real pipeline run needs Howard input, build agent, harmoniser and references")
    from gwas_agentic_ai.tools.build_resolver import GenomeBuildResolverAdapter
    from gwas_agentic_ai.tools.harmonisation import AuthoritativeHarmonisationAdapter

    project = Path(__file__).resolve().parents[2]
    harmoniser_root = Path(os.environ["GWAS_HARMONISER_ROOT"])
    reference_root = Path(os.environ["GWAS_HARMONISATION_REFERENCE_ROOT"])
    registry = yaml.safe_load((project / "benchmarks/truth_sets/harmonisation/reference_checksums.yaml").read_text())
    role_paths = {
        "grch37_fasta": "grch37/fasta/human_g1k_v37.fasta", "grch37_fasta_index": "grch37/fasta/human_g1k_v37.fasta.fai",
        "grch37_dbsnp": "grch37/dbsnp/GCF_000001405.25.gz", "grch37_dbsnp_index": "grch37/dbsnp/GCF_000001405.25.gz.tbi",
        "grch37_to_grch38_chain": "chains/hg19ToHg38.over.chain.gz",
    }
    identity = ReferenceIdentityV1(
        reference_id="grch37-assets", name="GRCh37 assets", version="2026-09-30", genome_build="GRCh37",
        artifacts=[ArtifactRefV1(artifact_id=a["role"], role=a["role"], uri=(reference_root / role_paths[a["role"]]).as_uri(),
                                 sha256=a["sha256"], size_bytes=a["size_bytes"])
                   for a in registry["assets"] if a["role"] in role_paths],
    )
    mapping = tmp_path / "howard_mapping.yaml"
    mapping.write_text(
        "snp_id: SNP\nchr: CHR\npos: BP\neffect_allele: A1\nother_allele: A2\n"
        "effect_allele_frequency: FREQ\nbeta: BETA\nse: SE\npvalue: P\npvalue_scale: raw\n", encoding="utf-8")
    study = tmp_path / "howard_study.yaml"
    study.write_text("phenotype_name: depression\nstudy_type: case_control\ngenome_build: GRCh37\n"
                     "n_cases: 246363\nn_controls: 561190\n", encoding="utf-8")
    store = RunStore(tmp_path / "results")
    result = run_build_and_harmonise(
        run_id="howard-10k-smoke", store=store,
        summary_path=Path(os.environ["GWAS_BUILD_HOWARD_INPUT"]), gate_policy=HIGH_ONLY, build_references=None,
        mapping_path=mapping, study_config_path=study,
        qc_profile_path=harmoniser_root / "configs" / "default_qc_profile.yaml",
        reference_bundle_path=harmoniser_root / "reference_bundles" / "reference-bundle.anju.yaml",
        harmonisation_references=[identity],
        build_port=GenomeBuildResolverAdapter(implementation_root=os.environ["GWAS_BUILD_AGENT_ROOT"]),
        harmonisation_port=AuthoritativeHarmonisationAdapter(
            implementation_root=harmoniser_root, python_executable=os.environ["GWAS_HARMONISER_PYTHON"]),
    )
    # DL-005: Howard's I/D-coded indels are excluded as indel_id_coding and no longer block the handoff.
    assert result.status == "COMPLETED"
    qc = json.loads((result.path / "qc_report.json").read_text())
    assert {"drop_gate", "palindrome_policy", "reference_mismatch_gate"} <= set(qc)
    assert qc["reference_mismatch_gate"]["indel_id_coding_rows"] > 0
    assert qc["reference_mismatch_gate"]["requires_review"] is False
    manifest = json.loads((result.path / "manifest.json").read_text())
    assert manifest["provenance"]["build_resolution"]["genome_build"] == "GRCh37"
    assert any(p.name.endswith(".harmonized.tsv.gz") for p in (result.path / "outputs" / "harmonisation").iterdir())
    assert store.verify("howard-10k-smoke") == []


def test_adapter_failure_is_finalized_as_failed_not_lost(tmp_path):
    from gwas_agentic_ai.tools.harmonisation import HarmonisationArtifactError

    store = RunStore(tmp_path / "results")
    kwargs = _common(tmp_path)
    result = run_build_and_harmonise(
        run_id="failed-run", store=store,
        build_port=_Build(_resolution(kwargs["summary_path"], GateDecision.PROCEED)),
        harmonisation_port=_Harmonise(HarmonisationArtifactError("reference mismatch in canonical output")),
        **kwargs,
    )
    assert result.status == "FAILED"
    qc = json.loads((result.path / "qc_report.json").read_text())
    assert qc["error"] == {"type": "HarmonisationArtifactError", "message": "reference mismatch in canonical output"}
    assert store.read_index()[-1]["status"] == "FAILED"
    assert store.verify("failed-run") == []


PASS_DROP = {"requires_review": False, "excluded_fraction": 0.0134, "max_excluded_fraction": 0.05}
REVIEW_DROP = {"requires_review": True, "excluded_fraction": 0.2, "max_excluded_fraction": 0.05}
PASS_MISMATCH = {"requires_review": False, "snv_reference_mismatch_fraction": 0.0, "max_fraction": 0.01}
REVIEW_MISMATCH = {"requires_review": True, "snv_reference_mismatch_fraction": 0.02, "max_fraction": 0.01}


@pytest.mark.parametrize(
    ("qc_report", "status", "reasons"),
    [
        ({"drop_gate": PASS_DROP, "reference_mismatch_gate": PASS_MISMATCH}, "COMPLETED", []),
        ({"drop_gate": REVIEW_DROP, "reference_mismatch_gate": PASS_MISMATCH}, "HUMAN_REVIEW_REQUIRED", ["drop_gate"]),
        ({"drop_gate": PASS_DROP, "reference_mismatch_gate": REVIEW_MISMATCH}, "HUMAN_REVIEW_REQUIRED",
         ["reference_mismatch_gate"]),
        # boundary: fraction == limit passes (the harmoniser rule is strictly greater)
        ({"drop_gate": {**PASS_DROP, "excluded_fraction": 0.05}, "reference_mismatch_gate": PASS_MISMATCH}, "COMPLETED", []),
        # stored verdict contradicted by its own numbers
        ({"drop_gate": {**PASS_DROP, "excluded_fraction": 0.33}, "reference_mismatch_gate": PASS_MISMATCH},
         "HUMAN_REVIEW_REQUIRED", ["drop_gate:QC_GATE_INCONSISTENT"]),
        ({"drop_gate": PASS_DROP, "reference_mismatch_gate": {**REVIEW_MISMATCH, "requires_review": False}},
         "HUMAN_REVIEW_REQUIRED", ["reference_mismatch_gate:QC_GATE_INCONSISTENT"]),
        # numbers missing, or the gate itself missing
        ({"drop_gate": {"requires_review": False}, "reference_mismatch_gate": PASS_MISMATCH},
         "HUMAN_REVIEW_REQUIRED", ["drop_gate:QC_GATE_UNCHECKABLE"]),
        ({"drop_gate": PASS_DROP}, "HUMAN_REVIEW_REQUIRED", ["reference_mismatch_gate:QC_GATE_UNCHECKABLE"]),
        ({}, "HUMAN_REVIEW_REQUIRED", ["drop_gate:QC_GATE_UNCHECKABLE", "reference_mismatch_gate:QC_GATE_UNCHECKABLE"]),
    ],
)
def test_qc_gates_decide_the_run_status(qc_report, status, reasons):
    from gwas_agentic_ai.orchestration.pipeline import harmonisation_status

    assert harmonisation_status(qc_report) == (status, reasons)


class _GateHarmoniser:
    """Successful harmonisation whose qc_metrics.json carries the given drop gate (via the Supervisor fixture)."""

    def __init__(self, drop_gate=None):
        from tests.supervisor_helpers import FakeHarmoniser

        self.fake = FakeHarmoniser(qc_gates={"drop_gate": drop_gate} if drop_gate else None)

    def harmonise(self, request):
        request.output_dir.rmdir()  # the pipeline pre-creates it; the fixture creates it itself
        return self.fake.harmonise(request)


@pytest.mark.parametrize(("drop_gate", "status", "reasons"), [
    (None, "COMPLETED", []),
    ({"requires_review": False, "excluded_fraction": 0.33, "max_excluded_fraction": 0.05},
     "HUMAN_REVIEW_REQUIRED", ["drop_gate:QC_GATE_INCONSISTENT"]),
    ({"requires_review": False, "max_excluded_fraction": 0.05}, "HUMAN_REVIEW_REQUIRED", ["drop_gate:QC_GATE_UNCHECKABLE"]),
])
def test_written_run_records_gate_consistency(tmp_path, drop_gate, status, reasons):
    store = RunStore(tmp_path / "results")
    kwargs = _common(tmp_path)
    result = run_build_and_harmonise(
        run_id="gate-run", store=store, build_port=_Build(_resolution(kwargs["summary_path"], GateDecision.PROCEED)),
        harmonisation_port=_GateHarmoniser(drop_gate), **kwargs,
    )
    assert result.status == status and store.read_index()[-1]["status"] == status
    qc = json.loads((result.path / "qc_report.json").read_text())
    assert qc["review_reasons"] == reasons
    expected = "CONSISTENT" if not reasons else reasons[0].split("QC_GATE_")[1]
    assert qc["gate_consistency"]["drop_gate"]["status"] == expected
    assert qc["gate_consistency"]["reference_mismatch_gate"]["status"] == "CONSISTENT"
    assert store.verify("gate-run") == []
