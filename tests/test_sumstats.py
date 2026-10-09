from __future__ import annotations

import gzip

import pytest

from gwas_postgwas.exceptions import InputValidationError
from gwas_postgwas.io.sumstats import inspect_summary_statistics, require_valid_variants


HEADER = "chromosome\tposition\tvariant_id\teffect_allele\tother_allele\tp_value\n"


def test_valid_summary_statistics(tmp_path):
    path = tmp_path / "sumstats.tsv"
    path.write_text(HEADER + "1\t100\trs1\tA\tG\t1e-9\n", encoding="utf-8")
    result = inspect_summary_statistics(path, "GRCh37")
    assert result.valid
    assert result.genome_build == "GRCh37"
    assert result.valid_rows == 1
    assert result.column_mapping["p_value"] == "p_value"


def test_gzip_summary_statistics(tmp_path):
    path = tmp_path / "sumstats.tsv.gz"
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write(HEADER + "chrX\t200\trs2\tC\tT\t0.2\n")
    variants = require_valid_variants(path, "hg19")
    assert variants[0].chromosome == "X"


def test_missing_required_column(tmp_path):
    path = tmp_path / "bad.tsv"
    path.write_text("CHR\tBP\tSNP\tA1\tA2\n1\t1\trs1\tA\tG\n", encoding="utf-8")
    result = inspect_summary_statistics(path, "GRCh37")
    assert not result.valid
    assert "p_value" in result.issues[0].message


@pytest.mark.parametrize("p_value", ["-0.1", "1.1", "not-a-number"])
def test_invalid_p_values(tmp_path, p_value):
    path = tmp_path / "bad_p.tsv"
    path.write_text(HEADER + f"1\t100\trs1\tA\tG\t{p_value}\n", encoding="utf-8")
    result = inspect_summary_statistics(path, "GRCh37")
    assert not result.valid
    assert result.issues[0].code == "invalid_row"


def test_duplicate_variants_are_rejected(tmp_path):
    path = tmp_path / "duplicate.tsv"
    path.write_text(
        HEADER + "1\t100\trs1\tA\tG\t0.1\n1\t100\trs1\tA\tG\t0.2\n",
        encoding="utf-8",
    )
    result = inspect_summary_statistics(path, "GRCh37")
    assert not result.valid
    assert result.duplicate_variant_ids == 1
    with pytest.raises(InputValidationError):
        require_valid_variants(path, "GRCh37")


def test_explicit_column_override(tmp_path):
    path = tmp_path / "custom.tsv"
    path.write_text("c\tx\tid\te\to\tpv\n1\t5\trs5\tA\tC\t0.5\n", encoding="utf-8")
    mapping = {
        "chromosome": "c", "position": "x", "variant_id": "id",
        "effect_allele": "e", "other_allele": "o", "p_value": "pv",
    }
    assert inspect_summary_statistics(path, "GRCh38", mapping).valid


def test_build_must_be_declared_and_supported(tmp_path):
    path = tmp_path / "sumstats.tsv"
    path.write_text(HEADER + "1\t100\trs1\tA\tG\t0.1\n", encoding="utf-8")
    result = inspect_summary_statistics(path, "unknown")
    assert not result.valid

