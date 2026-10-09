import os
import sys
from pathlib import Path

import pytest

from gwas_agentic_ai.tools.evidence import AuthoritativeEvidenceAdapter
from tests.evidence_helpers import make_evidence_request


@pytest.mark.scientific_external
@pytest.mark.skipif(
    not os.environ.get("GWAS_AGENTIC_RUN_LIVE_EVIDENCE"),
    reason="live PubMed/Europe PMC retrieval requires explicit opt-in and network access",
)
def test_live_pubmed_europe_pmc_retrieval(tmp_path):
    root_value = os.environ.get("GWAS_AGENTIC_LITERATURE_ROOT")
    if not root_value:
        pytest.skip("GWAS_AGENTIC_LITERATURE_ROOT is not configured")
    request = make_evidence_request(tmp_path, query="GENE1 genome-wide association study")
    result = AuthoritativeEvidenceAdapter(
        implementation_root=Path(root_value), python_executable=sys.executable
    ).retrieve(request, output_dir=tmp_path / "live")
    assert result.bundle.query_records
