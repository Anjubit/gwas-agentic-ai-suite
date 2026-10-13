from __future__ import annotations

import csv
import gzip
import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from gwas_agentic_ai.contracts.base import ArtifactRefV1, ProvenanceLinkV1, ReferenceIdentityV1
from gwas_agentic_ai.contracts.build import BuildConfidence, BuildResolutionStatus, BuildResolutionV1
from gwas_agentic_ai.contracts.enums import GateDecision, GenomeBuild
from gwas_agentic_ai.provenance.pins import load_tool_pins
from gwas_agentic_ai.tools.harmonisation import AuthoritativeHarmonisationAdapter, HarmonisationRequestV1


pytestmark = pytest.mark.scientific_external


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def test_real_grch37_adapter_boundary(tmp_path):
    harmoniser_root_value = os.getenv("GWAS_HARMONISER_ROOT")
    reference_root_value = os.getenv("GWAS_HARMONISATION_REFERENCE_ROOT")
    python_value = os.getenv("GWAS_HARMONISER_PYTHON")
    if not all((harmoniser_root_value, reference_root_value, python_value)):
        pytest.skip("real harmonisation adapter requires configured implementation, references, and Python")
    root = Path(harmoniser_root_value)
    reference_root = Path(reference_root_value)
    python = Path(python_value)
    project_root = Path(__file__).resolve().parents[3]
    input_path = project_root / "benchmarks" / "truth_sets" / "harmonisation" / "fixtures" / "grch37_reference_cases.tsv"
    checksum_registry = yaml.safe_load(
        (project_root / "benchmarks" / "truth_sets" / "harmonisation" / "reference_checksums.yaml").read_text(encoding="utf-8")
    )
    paths_by_role = {
        "grch37_fasta": reference_root / "grch37" / "fasta" / "human_g1k_v37.fasta",
        "grch37_fasta_index": reference_root / "grch37" / "fasta" / "human_g1k_v37.fasta.fai",
        "grch37_dbsnp": reference_root / "grch37" / "dbsnp" / "GCF_000001405.25.gz",
        "grch37_dbsnp_index": reference_root / "grch37" / "dbsnp" / "GCF_000001405.25.gz.tbi",
        "grch37_to_grch38_chain": reference_root / "chains" / "hg19ToHg38.over.chain.gz",
        "grch37_af": reference_root / "grch37" / "af" / "ALL.wgs.phase3_shapeit2_mvncall_integrated_v5c.20130502.sites.vcf.gz",
        "grch37_af_index": reference_root / "grch37" / "af" / "ALL.wgs.phase3_shapeit2_mvncall_integrated_v5c.20130502.sites.vcf.gz.tbi",
    }
    reference_artifacts = []
    for asset in checksum_registry["assets"]:
        path = paths_by_role[asset["role"]]
        reference_artifacts.append(
            ArtifactRefV1(
                artifact_id=f"phase2b:{asset['role']}",
                role=asset["role"],
                uri=path.resolve().as_uri(),
                sha256=asset["sha256"],
                size_bytes=asset["size_bytes"],
            )
        )
    reference = ReferenceIdentityV1(
        reference_id="phase2b-grch37-validation-assets",
        name="Phase 2B local GRCh37 validation bundle",
        version="2026-09-30",
        genome_build="GRCh37",
        artifacts=reference_artifacts,
        metadata={"review_status": checksum_registry["review_status"]},
    )
    input_artifact = ArtifactRefV1(
        artifact_id="phase2b:input",
        role="summary_statistics",
        uri=input_path.resolve().as_uri(),
        sha256=_sha256(input_path),
        size_bytes=input_path.stat().st_size,
    )
    resolution = BuildResolutionV1(
        resolution_id="phase2b:resolution",
        input_artifact=input_artifact,
        status=BuildResolutionStatus.RESOLVED,
        genome_build=GenomeBuild.GRCH37,
        confidence=BuildConfidence.HIGH,
        method="reviewed-phase2b-fixture",
        gate_decision=GateDecision.PROCEED,
        provenance=ProvenanceLinkV1(run_id="phase2b-real-adapter", recorded_at=datetime.now(UTC)),
    )
    request = HarmonisationRequestV1(
        run_id="phase2b-real-adapter",
        harmonisation_id="phase2b-real-adapter",
        input_path=input_path,
        build_resolution=resolution,
        mapping_path=root / "configs" / "validation" / "local_glaucoma_mtag_mapping.yaml",
        study_config_path=root / "configs" / "validation" / "local_glaucoma_mtag_study.runtime.yaml",
        qc_profile_path=root / "configs" / "default_qc_profile.yaml",
        reference_bundle_path=root / "reference_bundles" / "reference-bundle.anju.yaml",
        references=[reference],
        output_dir=tmp_path / "adapter-output",
        output_prefix="phase2b-real-adapter-canonical-grch37",
    )

    manifest = AuthoritativeHarmonisationAdapter(
        implementation_root=root,
        python_executable=python,
    ).harmonise(request)

    assert manifest.canonical_output is not None
    assert manifest.canonical_output.row_count == 5
    assert manifest.canonical_output.included_rows == 3
    assert manifest.canonical_output.review_rows == 2
    assert manifest.analysis_ready_output is not None
    assert manifest.analysis_ready_output.row_count == 3
    assert manifest.analysis_ready_output.excluded_rows == 0
    assert manifest.analysis_ready_output.review_rows == 0
    assert (
        manifest.analysis_ready_output.analysis_ready_lineage.parent_full_artifact.sha256
        == manifest.canonical_output.data_artifact.sha256
    )
    output_path = Path(manifest.canonical_output.data_artifact.uri.removeprefix("file://"))
    with gzip.open(output_path, "rt", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    corrected = next(row for row in rows if row["source_row_id"] == "row-000000000002")
    assert corrected["effect_allele"] == "G"
    assert corrected["other_allele"] == "T"
    assert float(corrected["beta"]) == pytest.approx(0.0220188750943)
    assert float(corrected["effect_allele_frequency"]) == pytest.approx(0.16725898)
    assert manifest.run_flags == {"palindrome_eaf_rule": False, "sample_size_source": "study_level_fallback"}
    # Pin identity needs the harmoniser as its own Git checkout; inside gwas-agentic-ai-suite it is a folder.
    is_checkout = (root / ".git").exists()
    if is_checkout:
        pin_warning = next(item for item in manifest.warnings if item.startswith("tool_pin="))
        pin = json.loads(pin_warning.removeprefix("tool_pin="))
        pinned = load_tool_pins()["gwas-harmonization-main"]
        assert pin["tool"] == "gwas-harmonization-main" and pin["tag"] == pinned["tag"]
        assert pin["pinned_commit"] == pinned["commit"] and pin["matches_pin"] is True
        tree_dirty = bool(
            subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True).stdout.strip()
        )
        assert ("harmoniser_git_dirty=true" in manifest.warnings) is tree_dirty

    gate_warning = next(item for item in manifest.warnings if item.startswith("drop_gate="))
    gate = json.loads(gate_warning.removeprefix("drop_gate="))
    assert ("drop_gate_requires_review=true" in manifest.warnings) is gate["requires_review"]
    if not is_checkout:
        pytest.skip(f"tool-pin identity not checked: {root} is not a Git checkout")


def test_real_adapter_keeps_per_variant_sample_size_through_h2(tmp_path):
    """Howard accuracy finding (2026-10-06): mapped per-variant N must survive, row by row, into the written H2."""
    harmoniser_root_value = os.getenv("GWAS_HARMONISER_ROOT")
    reference_root_value = os.getenv("GWAS_HARMONISATION_REFERENCE_ROOT")
    python_value = os.getenv("GWAS_HARMONISER_PYTHON")
    if not all((harmoniser_root_value, reference_root_value, python_value)):
        pytest.skip("real harmonisation adapter requires configured implementation, references, and Python")
    root, reference_root = Path(harmoniser_root_value), Path(reference_root_value)
    project_root = Path(__file__).resolve().parents[3]
    fixture = project_root / "benchmarks" / "truth_sets" / "harmonisation" / "fixtures" / "grch37_reference_cases.tsv"
    lines = fixture.read_text(encoding="utf-8").splitlines()
    cases = ["248747", "121198", "247750", "100001", "99999"]
    controls = ["563180", "329421", "556822", "200002", "199998"]
    input_path = tmp_path / "per_variant_n.tsv"  # derived copy; the truth-set fixture is not modified
    input_path.write_text("\n".join([lines[0] + "\tN_cases\tN_controls"] + [
        f"{line}\t{a}\t{b}" for line, a, b in zip(lines[1:], cases, controls)]) + "\n", encoding="utf-8")
    mapping = yaml.safe_load((root / "configs" / "validation" / "local_glaucoma_mtag_mapping.yaml").read_text())
    mapping_path = tmp_path / "mapping.yaml"
    mapping_path.write_text(yaml.safe_dump({**mapping, "n_cases": "N_cases", "n_controls": "N_controls"}))
    checksum_registry = yaml.safe_load(
        (project_root / "benchmarks" / "truth_sets" / "harmonisation" / "reference_checksums.yaml").read_text(encoding="utf-8"))
    paths_by_role = {
        "grch37_fasta": reference_root / "grch37" / "fasta" / "human_g1k_v37.fasta",
        "grch37_fasta_index": reference_root / "grch37" / "fasta" / "human_g1k_v37.fasta.fai",
        "grch37_dbsnp": reference_root / "grch37" / "dbsnp" / "GCF_000001405.25.gz",
        "grch37_dbsnp_index": reference_root / "grch37" / "dbsnp" / "GCF_000001405.25.gz.tbi",
        "grch37_to_grch38_chain": reference_root / "chains" / "hg19ToHg38.over.chain.gz",
        "grch37_af": reference_root / "grch37" / "af" / "ALL.wgs.phase3_shapeit2_mvncall_integrated_v5c.20130502.sites.vcf.gz",
        "grch37_af_index": reference_root / "grch37" / "af" / "ALL.wgs.phase3_shapeit2_mvncall_integrated_v5c.20130502.sites.vcf.gz.tbi",
    }
    reference = ReferenceIdentityV1(
        reference_id="phase2b-grch37-validation-assets", name="Phase 2B local GRCh37 validation bundle",
        version="2026-09-30", genome_build="GRCh37",
        artifacts=[ArtifactRefV1(artifact_id=f"phase2b:{a['role']}", role=a["role"],
                                 uri=paths_by_role[a["role"]].resolve().as_uri(), sha256=a["sha256"],
                                 size_bytes=a["size_bytes"]) for a in checksum_registry["assets"]],
        metadata={"review_status": checksum_registry["review_status"]},
    )
    input_artifact = ArtifactRefV1(artifact_id="per-variant-n:input", role="summary_statistics",
                                   uri=input_path.resolve().as_uri(), sha256=_sha256(input_path),
                                   size_bytes=input_path.stat().st_size)
    resolution = BuildResolutionV1(
        resolution_id="per-variant-n:resolution", input_artifact=input_artifact,
        status=BuildResolutionStatus.RESOLVED, genome_build=GenomeBuild.GRCH37, confidence=BuildConfidence.HIGH,
        method="reviewed-phase2b-fixture", gate_decision=GateDecision.PROCEED,
        provenance=ProvenanceLinkV1(run_id="per-variant-n", recorded_at=datetime.now(UTC)),
    )
    request = HarmonisationRequestV1(
        run_id="per-variant-n", harmonisation_id="per-variant-n", input_path=input_path, build_resolution=resolution,
        mapping_path=mapping_path,
        study_config_path=root / "configs" / "validation" / "local_glaucoma_mtag_study.runtime.yaml",
        qc_profile_path=root / "configs" / "default_qc_profile.yaml",
        reference_bundle_path=root / "reference_bundles" / "reference-bundle.anju.yaml",
        references=[reference], output_dir=tmp_path / "adapter-output", output_prefix="per-variant-n-canonical-grch37",
    )
    manifest = AuthoritativeHarmonisationAdapter(implementation_root=root, python_executable=Path(python_value)).harmonise(request)
    assert manifest.run_flags["sample_size_source"] == "per_variant"
    expected = {f"row-{i:012d}": (a, b) for i, (a, b) in enumerate(zip(cases, controls), start=1)}
    h2_path = Path(manifest.analysis_ready_output.data_artifact.uri.removeprefix("file://"))
    assert _sha256(h2_path) == manifest.analysis_ready_output.data_artifact.sha256
    with gzip.open(h2_path, "rt", encoding="utf-8", newline="") as handle:
        h2 = list(csv.DictReader(handle, delimiter="\t"))
    assert len(h2) == manifest.analysis_ready_output.row_count == 3
    for row in h2:  # reloaded from the written artifact
        a, b = expected[row["source_row_id"]]
        assert (row["n_cases"], row["n_controls"], row["sample_size_source"]) == (a, b, "per_variant")
        assert row["total_n"] == str(int(a) + int(b))
        assert float(row["neff"]) == pytest.approx(4.0 / (1 / int(a) + 1 / int(b)), rel=1e-11)
    assert len({row["n_cases"] for row in h2}) == 3  # N differs by row and is not replaced by a constant
