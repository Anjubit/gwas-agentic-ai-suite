from __future__ import annotations

import gzip
import hashlib

import pytest

from gwas_agentic_ai.tools.harmonisation.analysis_ready import analysis_ready_gzip_bytes
from gwas_agentic_ai.tools.postgwas.errors import PostGWASInputError
from gwas_agentic_ai.tools.postgwas.validation import (
    open_rows,
    validate_analysis_ready_lineage,
)
from postgwas_helpers import make_request


def _validate(request) -> None:
    manifest = request.harmonisation_manifest
    full = manifest.canonical_output
    ready = manifest.analysis_ready_output
    assert full is not None and ready is not None
    validate_analysis_ready_lineage(
        full_path=request.analysis_ready_artifact_path.parent / "canonical.full.tsv.gz",
        analysis_ready_path=request.analysis_ready_artifact_path,
        full_contract=full,
        analysis_ready_contract=ready,
    )


def _rewrite_ready_with_all_full_rows(request) -> None:
    full_path = request.analysis_ready_artifact_path.parent / "canonical.full.tsv.gz"
    headers, iterator = open_rows(full_path)
    rows = list(iterator)
    with gzip.open(request.analysis_ready_artifact_path, "wt", encoding="utf-8", newline="") as handle:
        handle.write("\t".join(headers) + "\n")
        for row in rows:
            handle.write("\t".join(row[column] for column in headers) + "\n")


def test_valid_analysis_ready_derivative_reloads_and_validates(tmp_path):
    request = make_request(tmp_path, excluded_rows=1, review_rows=1)
    _validate(request)
    _, rows = open_rows(request.analysis_ready_artifact_path)
    assert [row["source_row_id"] for row in rows] == ["row-1", "row-2"]


def test_excluded_row_leaking_into_analysis_ready_is_rejected(tmp_path):
    request = make_request(tmp_path, excluded_rows=1)
    _rewrite_ready_with_all_full_rows(request)
    with pytest.raises(PostGWASInputError, match="exact ordered PASS derivative"):
        _validate(request)


def test_review_row_leaking_into_analysis_ready_is_rejected(tmp_path):
    request = make_request(tmp_path, review_rows=1)
    _rewrite_ready_with_all_full_rows(request)
    with pytest.raises(PostGWASInputError, match="exact ordered PASS derivative"):
        _validate(request)


def test_source_row_id_lineage_failure_is_rejected(tmp_path):
    rows = [
        ["row-1", "rs1", "rs1", "rs1", "input", "false", "1", "100", "G", "A", "A", "G", "1e-9", "GRCh37", "true", "NA"],
        ["row-1", "rs2", "rs2", "rs2", "input", "false", "1", "150", "T", "C", "C", "T", "1e-6", "GRCh37", "true", "NA"],
    ]
    request = make_request(tmp_path, rows=rows)
    with pytest.raises(PostGWASInputError, match="source_row_id lineage"):
        _validate(request)


def test_deterministic_regeneration_has_identical_sha256(tmp_path):
    request = make_request(tmp_path, excluded_rows=1, review_rows=1)
    full_path = request.analysis_ready_artifact_path.parent / "canonical.full.tsv.gz"
    columns, iterator = open_rows(full_path)
    rows = list(iterator)
    payload_one, counts_one = analysis_ready_gzip_bytes(columns=columns, full_rows=rows)
    payload_two, counts_two = analysis_ready_gzip_bytes(columns=columns, full_rows=rows)
    assert counts_one == counts_two == (2, 1, 1)
    assert hashlib.sha256(payload_one).hexdigest() == hashlib.sha256(payload_two).hexdigest()
    assert hashlib.sha256(payload_one).hexdigest() == request.harmonisation_manifest.analysis_ready_output.data_artifact.sha256
