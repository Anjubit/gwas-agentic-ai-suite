import os

import pytest


@pytest.mark.scientific_external
def test_real_grch37_plink_integration_requires_reviewed_panel():
    if not os.environ.get("GWAS_POSTGWAS_GRCH37_LD_PANEL"):
        pytest.skip("no reviewed GRCh37 ancestry-matched LD panel configured")
    pytest.fail("external panel configured but the reviewed Phase 2C runner has not been supplied")


@pytest.mark.scientific_external
def test_real_build_matched_local_vep_requires_cache_and_fasta():
    if not os.environ.get("GWAS_POSTGWAS_VEP_CACHE"):
        pytest.skip("no build-matched local VEP executable/cache/FASTA registry configured")
    pytest.fail("external VEP cache configured but the reviewed Phase 2C runner has not been supplied")
