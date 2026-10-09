import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.enums import GenomeBuild, HarmonisationStatus
from gwas_agentic_ai.contracts.sumstats import CanonicalSumstatsRecordV1


def row(**updates):
    values = dict(
        row_id="row-1",
        chromosome="1",
        position=123,
        effect_allele="A",
        other_allele="G",
        reference_allele="G",
        alternate_allele="A",
        beta=0.2,
        p_value=0.01,
        genome_build=GenomeBuild.GRCH37,
        harmonisation_status=HarmonisationStatus.INCLUDED,
        source_row=2,
        source_file="input.tsv",
    )
    values.update(updates)
    return CanonicalSumstatsRecordV1(**values)


def test_effect_and_genomic_alleles_are_independent_fields():
    record = row(effect_allele="T", other_allele="C", reference_allele="A", alternate_allele="G")
    assert record.effect_allele != record.reference_allele
    assert record.other_allele != record.alternate_allele


def test_effect_alleles_must_be_a_pair():
    with pytest.raises(ValidationError):
        row(other_allele=None)


def test_ref_alt_must_be_a_pair():
    with pytest.raises(ValidationError):
        row(alternate_allele=None)


def test_excluded_row_requires_reason():
    with pytest.raises(ValidationError):
        row(harmonisation_status=HarmonisationStatus.EXCLUDED)


def test_unknown_build_is_not_a_valid_canonical_value():
    with pytest.raises(ValidationError):
        row(genome_build="UNKNOWN")
