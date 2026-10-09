from __future__ import annotations

import csv
import json
import os
from pathlib import Path

import pytest

from gwas_agentic_ai.contracts.enums import ResultStatus
from gwas_agentic_ai.contracts.harmonisation import HarmonisationManifestV1
from gwas_agentic_ai.contracts.sumstats import AnalysisReadyLineageV1, CanonicalSumstatsV1
from gwas_agentic_ai.tools.postgwas.adapter import AuthoritativePostGWASAdapter
from gwas_agentic_ai.tools.postgwas.errors import (
    PostGWASExecutionError,
    PostGWASGateError,
    PostGWASInputError,
)
from postgwas_helpers import artifact, make_request


if not os.environ.get("GWAS_POSTGWAS_ROOT"):
    raise RuntimeError("GWAS_POSTGWAS_ROOT is not set; source setup_env.sh at the repository root")
POSTGWAS_ROOT = Path(os.environ["GWAS_POSTGWAS_ROOT"])
PYTHON = POSTGWAS_ROOT / ".venv/bin/python"


def adapter():
    return AuthoritativePostGWASAdapter(
        implementation_root=POSTGWAS_ROOT, python_executable=PYTHON
    )


def _replace_analysis_ready_contract(request, ready):
    manifest_values = request.harmonisation_manifest.model_dump()
    manifest_values["analysis_ready_output"] = ready.model_dump()
    manifest = HarmonisationManifestV1(**manifest_values)
    manifest_path = Path(request.harmonisation_manifest_artifact.uri.removeprefix("file://"))
    manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    return request.model_copy(update={
        "harmonisation_manifest": manifest,
        "harmonisation_manifest_artifact": artifact(
            manifest_path, "harm-manifest", "harmonisation_manifest"
        ),
    })


def test_artifact_level_pipeline_uses_canonical_snp_id_and_verifies_outputs(tmp_path):
    request = make_request(tmp_path)
    execution = adapter().run(request)
    assert execution.result.status == ResultStatus.SUCCEEDED
    assert execution.result.ancestry == "EUR"
    clump_input = request.output_dir / "scientific/clumping/plink_clump_input.tsv"
    with clump_input.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    assert [row["SNP"] for row in rows] == ["rs1", "rs2"]
    loci = (request.output_dir / "scientific/clumping/loci.tsv").read_text(encoding="utf-8")
    assert "rs1" in loci and "rs2" in loci
    priorities = list(csv.DictReader(
        (request.output_dir / "scientific/prioritisation/gene_prioritisation.tsv").open(),
        delimiter="\t",
    ))
    assert priorities[0]["gene_id"] == "ENSG1"
    assert "does not establish that a gene is causal" in priorities[0]["limitations"]
    manifest = json.loads(execution.integration_manifest_path.read_text(encoding="utf-8"))
    assert manifest["full_canonical_artifact_sha256"] == request.harmonisation_manifest.canonical_output.data_artifact.sha256
    assert manifest["analysis_ready_artifact_sha256"] == request.harmonisation_manifest.analysis_ready_output.data_artifact.sha256
    assert all(item.sha256 for item in execution.result_manifest.outputs)


def test_build_mismatch_blocks_before_execution(tmp_path):
    request = make_request(tmp_path, config_build="GRCh38")
    with pytest.raises(PostGWASGateError, match="configuration build"):
        adapter().run(request)


def test_analysis_ready_artifact_checksum_mismatch_blocks(tmp_path):
    request = make_request(tmp_path)
    with request.analysis_ready_artifact_path.open("ab") as handle:
        handle.write(b"changed")
    with pytest.raises(PostGWASInputError, match="SHA256 mismatch"):
        adapter().run(request)


def test_build_resolved_source_input_hash_mismatch_blocks(tmp_path):
    request = make_request(tmp_path)
    source = Path(request.harmonisation_manifest.input_artifact.uri.removeprefix("file://"))
    source.write_text("changed\n", encoding="utf-8")
    with pytest.raises(PostGWASInputError, match="source input SHA256 mismatch"):
        adapter().run(request)


def test_harmonisation_manifest_hash_mismatch_blocks(tmp_path):
    request = make_request(tmp_path)
    path = Path(request.harmonisation_manifest_artifact.uri.removeprefix("file://"))
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(PostGWASInputError, match="SHA256 mismatch"):
        adapter().run(request)


@pytest.mark.parametrize("status", [ResultStatus.FAILED, ResultStatus.BLOCKED, ResultStatus.PARTIAL])
def test_harmonisation_not_approved_blocks(tmp_path, status):
    request = make_request(tmp_path, status=status)
    with pytest.raises(PostGWASGateError, match="did not produce an approved"):
        adapter().run(request)


def test_full_artifact_may_account_for_review_or_excluded_rows(tmp_path):
    request = make_request(tmp_path, review_rows=1, excluded_rows=1)
    execution = adapter().run(request)
    assert execution.result.status == ResultStatus.SUCCEEDED


def test_wrong_analysis_ready_parent_sha256_blocks(tmp_path):
    request = make_request(tmp_path)
    full = request.harmonisation_manifest.canonical_output
    ready = request.harmonisation_manifest.analysis_ready_output
    assert full is not None and ready is not None and ready.analysis_ready_lineage is not None
    wrong_parent = full.data_artifact.model_copy(update={"sha256": "0" * 64})
    lineage = AnalysisReadyLineageV1(
        **{
            **ready.analysis_ready_lineage.model_dump(),
            "parent_full_artifact": wrong_parent.model_dump(),
        }
    )
    ready_values = ready.model_dump()
    ready_values.update({
        "source_artifacts": [wrong_parent.model_dump()],
        "analysis_ready_lineage": lineage.model_dump(),
    })
    request = _replace_analysis_ready_contract(request, CanonicalSumstatsV1(**ready_values))
    with pytest.raises(PostGWASGateError, match="parent does not identify"):
        adapter().run(request)


def test_inconsistent_filtering_policy_blocks(tmp_path):
    request = make_request(tmp_path)
    ready = request.harmonisation_manifest.analysis_ready_output
    assert ready is not None and ready.analysis_ready_lineage is not None
    lineage = AnalysisReadyLineageV1(
        **{
            **ready.analysis_ready_lineage.model_dump(),
            "filtering_policy_version": "unexpected",
        }
    )
    ready_values = ready.model_dump()
    ready_values["analysis_ready_lineage"] = lineage.model_dump()
    request = _replace_analysis_ready_contract(request, CanonicalSumstatsV1(**ready_values))
    with pytest.raises(PostGWASGateError, match="filtering policy"):
        adapter().run(request)


def test_effect_alleles_are_not_used_as_ref_alt_for_local_vep(tmp_path):
    row = ["row-1", "rs1", "rs1", "rs1", "input", "false", "1", "100", "G", "A", "NA", "NA", "1e-9", "GRCh37", "true", "NA"]
    request = make_request(tmp_path, rows=[row], local_vep=True)
    with pytest.raises(PostGWASInputError, match="EA/OA are not substitutes"):
        adapter().run(request)


def test_vep_build_mismatch_blocks(tmp_path):
    request = make_request(tmp_path)
    request.configuration["annotation"]["genome_build"] = "GRCh38"
    with pytest.raises(PostGWASGateError, match="annotation build"):
        adapter().run(request)


def test_ld_ancestry_must_match_registered_identity(tmp_path):
    request = make_request(tmp_path)
    request.configuration["reference_panel"]["ancestry"] = "AFR"
    with pytest.raises(PostGWASInputError, match="ancestry"):
        adapter().run(request)


def test_authoritative_tool_failure_is_propagated(tmp_path):
    request = make_request(tmp_path, failing_plink=True)
    with pytest.raises(PostGWASExecutionError, match="exit code"):
        adapter().run(request)


def test_integration_manifest_records_plink_version_from_clumping(tmp_path):
    execution = adapter().run(make_request(tmp_path))
    manifest = json.loads(execution.integration_manifest_path.read_text(encoding="utf-8"))
    assert manifest["plink_version"] == "PLINK v1.90b6.26 64-bit"
