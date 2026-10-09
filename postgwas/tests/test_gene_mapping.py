from __future__ import annotations

import pytest

from gwas_postgwas.annotation.gene_mapping import GeneInterval, interval_distance, map_variants_to_genes
from gwas_postgwas.annotation.vep import VEPAnnotation, VEPGeneConsequence
from gwas_postgwas.exceptions import GenomeBuildMismatchError
from gwas_postgwas.loci.locus_definition import LocusRecord


def locus(build="GRCh37", locus_id="L0001", p=1e-9):
    return LocusRecord(
        locus_id, "rs1", "1", 100, p, ("rs1",), 1,
        "genome_wide_significant", 5e-8, 1e-5, 0.1, 250,
        "ref", "EUR", build, "plink1.9", ("plink",),
    )


def annotation(build="GRCh37"):
    consequence = VEPGeneConsequence(
        "ENSG1", "GENE1", ("missense_variant",), "MODERATE", True, True, True, None
    )
    return VEPAnnotation("rs1", "1", 100, 100, "A/G", build, "missense_variant", (consequence,))


def test_interval_distance():
    assert interval_distance(100, 90, 110) == 0
    assert interval_distance(80, 90, 110) == 10
    assert interval_distance(120, 90, 110) == 10


def test_mapping_returns_all_evidence_types():
    genes = [
        GeneInterval("ENSG1", "GENE1", "1", 90, 110, "GRCh37"),
        GeneInterval("ENSG2", "GENE2", "1", 150, 200, "GRCh37"),
    ]
    evidence = map_variants_to_genes(
        [locus()], [annotation()], gwas_build="GRCh37", annotation_build="GRCh37",
        gene_intervals=genes, gene_reference_build="GRCh37", proximity_window=100,
    )
    methods = {(row.gene_id, row.mapping_method) for row in evidence}
    assert ("ENSG1", "coding_consequence") in methods
    assert ("ENSG1", "overlap") in methods
    assert ("ENSG1", "nearest") in methods
    assert ("ENSG2", "proximity") in methods


def test_variant_with_no_mapped_gene_is_safe():
    empty = VEPAnnotation("rs1", "1", 100, 100, None, "GRCh37", None, ())
    assert map_variants_to_genes(
        [locus()], [empty], gwas_build="GRCh37", annotation_build="GRCh37"
    ) == []


def test_annotation_build_mismatch_stops():
    with pytest.raises(GenomeBuildMismatchError):
        map_variants_to_genes(
            [locus("GRCh36")], [annotation("GRCh38")],
            gwas_build="GRCh36", annotation_build="GRCh38",
        )


def test_multiple_genes_for_one_locus_are_preserved():
    genes = [
        GeneInterval("ENSG1", "GENE1", "1", 90, 95, "GRCh37"),
        GeneInterval("ENSG2", "GENE2", "1", 105, 110, "GRCh37"),
    ]
    empty = VEPAnnotation("rs1", "1", 100, 100, None, "GRCh37", None, ())
    evidence = map_variants_to_genes(
        [locus()], [empty], gwas_build="GRCh37", annotation_build="GRCh37",
        gene_intervals=genes, gene_reference_build="GRCh37", proximity_window=10,
    )
    nearest = [item for item in evidence if item.mapping_method == "nearest"]
    assert {item.gene_id for item in nearest} == {"ENSG1", "ENSG2"}
