import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.enums import GenomeBuild, ResultStatus
from gwas_agentic_ai.contracts.postgwas import PostGWASOperation, PostGWASResultV1


def test_clumping_requires_ancestry_and_ld_panel(artifact, provenance):
    with pytest.raises(ValidationError):
        PostGWASResultV1(
            analysis_id="analysis-1",
            status=ResultStatus.BLOCKED,
            canonical_input=artifact,
            genome_build=GenomeBuild.GRCH37,
            operations_requested=[PostGWASOperation.PLINK_CLUMPING],
            provenance=provenance,
        )
