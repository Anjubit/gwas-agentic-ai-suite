from pathlib import Path

import pytest

from gwas_postgwas.annotation.gene_mapping import interval_distance, map_variants_to_genes, read_gene_intervals
from gwas_postgwas.annotation.vep import parse_vep_json
from gwas_postgwas.exceptions import GenomeBuildMismatchError
from gwas_postgwas.loci.clumping import parse_plink_clumped
from gwas_postgwas.loci.locus_definition import construct_loci


FIXTURES = Path(__file__).parent / "fixtures"


def test_historical_project4_clumps_remain_exploratory():
    parsed = parse_plink_clumped(FIXTURES / "project4_clumps_minimal.clumped")
    loci = construct_loci(
        parsed, p1=1e-4, p2=0.01, r2=0.2, kb=250,
        reference_panel="historical-hapmap", ancestry="mixed/educational",
        genome_build="GRCh36", method="plink1.9", command_used=["plink"],
    )
    assert len(loci) == 15
    assert all(locus.locus_label == "exploratory" for locus in loci)


def test_project4_vep_fixture_and_historical_build_mismatch():
    annotations = parse_vep_json(FIXTURES / "project4_vep_trimmed.json")
    assert len(annotations) == 2
    parsed = parse_plink_clumped(FIXTURES / "project4_clumps_minimal.clumped")
    loci = construct_loci(
        parsed, p1=1e-4, p2=0.01, r2=0.2, kb=250,
        reference_panel="historical-hapmap", ancestry="mixed/educational",
        genome_build="GRCh36", method="plink1.9", command_used=["plink"],
    )
    with pytest.raises(GenomeBuildMismatchError):
        map_variants_to_genes(
            loci, annotations, gwas_build="GRCh36", annotation_build="GRCh38"
        )


def test_historical_distance_calculation_is_reproduced():
    assert interval_distance(82648162, 82584231, 82592209) == 55953
    assert interval_distance(76436872, 76397497, 76442071) == 0

