"""POSITIONAL_ONLY annotation: explicit declaration only, VEP NOT_RUN recorded, everything else fails closed."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path

import pytest

from gwas_agentic_ai.contracts.postgwas import PostGWASOperation
from gwas_agentic_ai.tools.postgwas.adapter import AuthoritativePostGWASAdapter
from gwas_agentic_ai.tools.postgwas.errors import PostGWASInputError
from postgwas_helpers import make_request

if not os.environ.get("GWAS_POSTGWAS_ROOT"):
    raise RuntimeError("GWAS_POSTGWAS_ROOT is not set; source setup_env.sh at the repository root")
POSTGWAS_ROOT = Path(os.environ["GWAS_POSTGWAS_ROOT"])
PYTHON = POSTGWAS_ROOT / ".venv/bin/python"


def adapter():
    if not PYTHON.exists():
        pytest.skip(f"post-GWAS environment not present at {PYTHON}")
    return AuthoritativePostGWASAdapter(implementation_root=POSTGWAS_ROOT, python_executable=PYTHON)


def test_undeclared_annotation_fails_closed(tmp_path):
    request = make_request(tmp_path)
    del request.configuration["annotation"]
    with pytest.raises(PostGWASInputError, match="explicit VEP/precomputed-annotation configuration"):
        adapter().run(request)


def test_unknown_annotation_mode_fails_closed(tmp_path):
    request = make_request(tmp_path, positional_only=True)
    request.configuration["annotation"]["mode"] = "POSITIONAL"
    with pytest.raises(PostGWASInputError, match="unsupported annotation mode"):
        adapter().run(request)


def test_positional_only_with_vep_configuration_fails_closed(tmp_path):
    request = make_request(tmp_path, positional_only=True)
    request.configuration["annotation"]["precomputed_json"] = str(tmp_path / "vep.json")
    with pytest.raises(PostGWASInputError, match="must not configure VEP"):
        adapter().run(request)


def test_positional_only_without_vep_reason_fails_closed(tmp_path):
    request = make_request(tmp_path, positional_only=True)
    request.configuration["annotation"]["vep_not_run_reason"] = " "
    with pytest.raises(PostGWASInputError, match="vep_not_run_reason"):
        adapter().run(request)


def test_positional_only_without_gene_reference_fails_closed(tmp_path):
    request = make_request(tmp_path, positional_only=True)
    del request.configuration["annotation"]["gene_reference"]
    with pytest.raises(PostGWASInputError, match="registered gene reference"):
        adapter().run(request)


def test_positional_only_operations_exclude_vep(tmp_path):
    result = adapter().run(make_request(tmp_path, positional_only=True)).result
    assert PostGWASOperation.VEP_ANNOTATION not in result.operations_requested
    assert result.operations_completed == [
        PostGWASOperation.PLINK_CLUMPING, PostGWASOperation.LOCUS_CONSTRUCTION,
        PostGWASOperation.POSITIONAL_GENE_MAPPING, PostGWASOperation.DETERMINISTIC_GENE_RANKING,
    ]
    assert result.variant_annotations_artifact is None
    assert any(item.startswith("VEP NOT_RUN: fixture: no VEP cache") for item in result.warnings)


def test_positional_only_manifest_records_vep_not_run(tmp_path):
    execution = adapter().run(make_request(tmp_path, positional_only=True))
    manifest = json.loads(execution.integration_manifest_path.read_text(encoding="utf-8"))
    assert manifest["vep"] == {"status": "NOT_RUN", "reason": "fixture: no VEP cache"}
    assert manifest["gene_mapping"]["mode"] == "positional_only"
    assert manifest["gene_mapping"]["mapped_variants"] == "lead"


def test_positional_only_written_gene_evidence_is_lead_positional(tmp_path):
    request = make_request(tmp_path, positional_only=True)
    adapter().run(request)
    path = request.output_dir / "scientific/mapping/gene_evidence.tsv"
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    assert rows and {row["variant_id"] for row in rows} == {row["lead_variant"] for row in rows}
    assert {row["source"] for row in rows} == {"gene_reference"}
    assert {(row["gene_id"], row["mapping_method"]) for row in rows} >= {("ENSG1", "nearest")}
