import pytest

from gwas_agentic_ai.tools.postgwas.errors import PostGWASInputError
from gwas_agentic_ai.tools.postgwas.validation import validate_canonical_rows
from postgwas_helpers import make_request


def test_existing_and_dbsnp_backfilled_snp_ids_are_accepted(tmp_path):
    request = make_request(tmp_path)
    count, headers = validate_canonical_rows(request.analysis_ready_artifact_path, require_ref_alt=False)
    assert count == 2
    assert "original_identifier" in headers
    assert "rsid_backfilled" in headers


def test_missing_canonical_snp_id_fails_closed(tmp_path):
    row = ["row-1", "NA", "NA", "NA", "NA", "false", "1", "100", "A", "G", "A", "G", "0.1", "GRCh37", "true", "NA"]
    request = make_request(tmp_path, rows=[row])
    with pytest.raises(PostGWASInputError, match="snp_id is missing"):
        validate_canonical_rows(request.analysis_ready_artifact_path, require_ref_alt=False)


def test_duplicate_canonical_snp_id_fails_closed(tmp_path):
    rows = [
        ["row-1", "rs1", "rs1", "rs1", "input", "false", "1", "100", "A", "G", "A", "G", "0.1", "GRCh37", "true", "NA"],
        ["row-2", "rs1", "rs1", "rs1", "input", "false", "1", "101", "A", "C", "A", "C", "0.2", "GRCh37", "true", "NA"],
    ]
    request = make_request(tmp_path, rows=rows)
    with pytest.raises(PostGWASInputError, match="duplicate canonical snp_id"):
        validate_canonical_rows(request.analysis_ready_artifact_path, require_ref_alt=False)


def test_explicit_non_rs_canonical_identifier_is_supported(tmp_path):
    row = ["row-1", "marker-1", "1:100:A:G", "NA", "input_non_rs", "false", "1", "100", "G", "A", "A", "G", "1e-9", "GRCh37", "true", "NA"]
    request = make_request(tmp_path, rows=[row])
    assert validate_canonical_rows(request.analysis_ready_artifact_path, require_ref_alt=False)[0] == 1
