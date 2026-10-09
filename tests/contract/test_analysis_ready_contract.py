from __future__ import annotations

import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.sumstats import (
    AnalysisReadyLineageV1,
    CanonicalArtifactRole,
    CanonicalSumstatsV1,
)
from postgwas_helpers import make_request


def test_full_artifact_with_only_pass_rows_is_explicit(tmp_path):
    full = make_request(tmp_path).harmonisation_manifest.canonical_output
    assert full is not None
    assert full.artifact_role == CanonicalArtifactRole.FULL_HARMONISATION
    assert (full.included_rows, full.excluded_rows, full.review_rows) == (2, 0, 0)


def test_full_artifact_accounts_for_excluded_rows(tmp_path):
    full = make_request(tmp_path, excluded_rows=1).harmonisation_manifest.canonical_output
    assert full is not None
    assert (full.included_rows, full.excluded_rows, full.review_rows) == (2, 1, 0)


def test_full_artifact_accounts_for_review_rows(tmp_path):
    full = make_request(tmp_path, review_rows=1).harmonisation_manifest.canonical_output
    assert full is not None
    assert (full.included_rows, full.excluded_rows, full.review_rows) == (2, 0, 1)


def test_analysis_ready_requires_parent_identity(tmp_path):
    ready = make_request(tmp_path).harmonisation_manifest.analysis_ready_output
    assert ready is not None
    values = ready.model_dump()
    values["analysis_ready_lineage"] = None
    with pytest.raises(ValidationError, match="require parent and filtering lineage"):
        CanonicalSumstatsV1(**values)


def test_analysis_ready_counts_must_reconcile(tmp_path):
    ready = make_request(tmp_path).harmonisation_manifest.analysis_ready_output
    assert ready is not None and ready.analysis_ready_lineage is not None
    values = ready.analysis_ready_lineage.model_dump()
    values["input_row_count"] += 1
    with pytest.raises(ValidationError, match="row counts must reconcile"):
        AnalysisReadyLineageV1(**values)
