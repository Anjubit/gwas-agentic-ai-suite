import pytest

from gwas_postgwas.loci.lead_variants import LocusLabel, classify_locus


def test_explicit_locus_labels():
    assert classify_locus(1e-9) == LocusLabel.GENOME_WIDE_SIGNIFICANT
    assert classify_locus(1e-6) == LocusLabel.SUGGESTIVE
    assert classify_locus(1e-4) == LocusLabel.EXPLORATORY


def test_invalid_threshold_order_is_rejected():
    with pytest.raises(ValueError):
        classify_locus(1e-6, genome_wide_threshold=1e-4, suggestive_threshold=1e-5)

