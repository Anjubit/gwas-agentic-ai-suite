from __future__ import annotations

import json

import pytest

from gwas_postgwas.annotation.vep import LocalVEPBackend, VEPConfig, parse_vep_json, write_vep_vcf
from gwas_postgwas.exceptions import AnnotationError
from gwas_postgwas.io.schemas import CanonicalVariant, GenomeBuild


def test_parse_protein_altering_vep_response(tmp_path):
    path = tmp_path / "vep.json"
    path.write_text(json.dumps([{
        "id": "rs1", "assembly_name": "GRCh37", "seq_region_name": "1",
        "start": 100, "end": 100, "allele_string": "A/G",
        "most_severe_consequence": "missense_variant",
        "transcript_consequences": [{
            "gene_id": "ENSG1", "gene_symbol": "GENE1",
            "consequence_terms": ["missense_variant"], "impact": "MODERATE"
        }]
    }]), encoding="utf-8")
    annotation = parse_vep_json(path)[0]
    assert annotation.genome_build == "GRCh37"
    assert annotation.gene_consequences[0].protein_altering


def test_local_vep_vcf_does_not_assume_effect_allele_is_alt(tmp_path):
    variant = CanonicalVariant("1", 100, "rs1", "A", "G", 0.1, GenomeBuild.GRCH37)
    with pytest.raises(AnnotationError, match="explicit reference_allele"):
        write_vep_vcf([variant], tmp_path / "input.vcf")


def test_local_vep_vcf_with_explicit_ref_alt(tmp_path):
    variant = CanonicalVariant(
        "1", 100, "rs1", "G", "A", 0.1, GenomeBuild.GRCH37,
        reference_allele="A", alternate_allele="G",
    )
    path = write_vep_vcf([variant], tmp_path / "input.vcf")
    assert "1\t100\trs1\tA\tG" in path.read_text()


def test_local_vep_command_records_reproducibility_parameters():
    backend = LocalVEPBackend(VEPConfig(
        genome_build="GRCh37", executable="vep", cache_dir="/cache",
        cache_version="115", fasta="/ref.fa",
    ))
    command = backend.build_command("input.vcf", "output.json")
    assert command[command.index("--assembly") + 1] == "GRCh37"
    assert command[command.index("--cache_version") + 1] == "115"
    assert command[command.index("--fasta") + 1] == "/ref.fa"


def test_upstream_vep_consequence_is_not_direct_overlap(tmp_path):
    path = tmp_path / "upstream.json"
    path.write_text(json.dumps([{
        "id": "rs2", "assembly_name": "GRCh37", "seq_region_name": "1",
        "start": 200, "end": 200, "most_severe_consequence": "upstream_gene_variant",
        "transcript_consequences": [{
            "gene_id": "ENSG2", "gene_symbol": "GENE2",
            "consequence_terms": ["upstream_gene_variant"], "distance": 500
        }]
    }]), encoding="utf-8")
    consequence = parse_vep_json(path)[0].gene_consequences[0]
    assert not consequence.overlaps_gene
    assert consequence.distance == 500
