"""Filename evidence uses only known assembly tokens; ID-less reference rows are counted apart from malformed rows."""

from __future__ import annotations

from pathlib import Path

import pytest

from gwas_build_agent.agent import GenomeBuildAgent
from gwas_build_agent.reference import build_position_index, open_reference
from gwas_build_agent.reference.table_reference import (
    ROW_MALFORMED, ROW_NO_VARIANT_ID, ROW_VALID, TabularReferenceProvider)
from gwas_build_agent.tools.filename_detector import detect_filename


@pytest.mark.parametrize("name,build", [
    ("cohort-Build37.tsv", "GRCh37"), ("x_hg19.txt.gz", "GRCh37"), ("b37_data.tsv", "GRCh37"),
    ("study.GRCh37.tsv", "GRCh37"), ("x_ncbi37.tsv", "GRCh37"), ("a.GRCh38.tsv", "GRCh38"),
    ("x_build_38.tsv", "GRCh38"), ("y-hg38.tsv", "GRCh38"), ("z_b38.tsv", "GRCh38"),
    ("NCBI36.tsv", "OTHER"), ("hg18-study.tsv", "OTHER"), ("x_build36.tsv", "OTHER"),
])
def test_known_build_tokens_are_recognised(name, build):
    (evidence,) = detect_filename(name)
    assert evidence.normalized_build == build and evidence.source == "filename"


@pytest.mark.parametrize("name", [
    "study_x_mixed_build_50_50.tsv", "study_build50.tsv", "x_b370.tsv", "hg190.tsv", "grch99.tsv",
    "sub37.tsv", "cohort_b12.tsv", "plain.tsv", "x_build_5.tsv",
])
def test_unknown_numbers_are_not_builds(name):
    assert detect_filename(name) == []


def test_row_classification_separates_missing_ids_from_malformed(tmp_path):
    table = tmp_path / "ref.tsv"
    table.write_text("SNPID\trsID\tCHR\tPOS\n1:1\trs1\t1\t100\n1:2\t\t1\t200\n1:3\trs3\tchrUn\t300\n"
                     "1:4\t\t1\tbad\n", encoding="utf-8")
    provider = TabularReferenceProvider(table)
    with provider._open() as handle:
        layout = provider._read_layout(handle)
        statuses = [provider._classify_row(line, layout)[0] for line in handle]
    assert statuses == [ROW_VALID, ROW_NO_VARIANT_ID, ROW_MALFORMED, ROW_MALFORMED]  # bad pos wins over empty ID
    result = provider.lookup({"rs1"}, set())
    assert (result.valid_rows, result.skipped_no_variant_id_rows, result.malformed_rows) == (1, 1, 2)


def _table(path: Path, rows: list[str]) -> Path:
    path.write_text("variant_id\tchromosome\tposition\n" + "".join(r + "\n" for r in rows), encoding="utf-8")
    return path


def test_warnings_report_skipped_rows_separately(tmp_path):
    rows37 = [f"rs{i}\t1\t{1000 + i}" for i in range(1, 160)] + ["\t1\t5", "rsX\t1\tbad"]
    rows38 = [f"rs{i}\t1\t{5000 + i}" for i in range(1, 160)] + ["\t1\t7"]
    ref37, ref38 = _table(tmp_path / "r37.tsv", rows37), _table(tmp_path / "r38.tsv", rows38)
    summary = tmp_path / "s.tsv"
    summary.write_text("SNP\tCHR\tBP\n" + "".join(f"rs{i}\t1\t{1000 + i}\n" for i in range(1, 160)), encoding="utf-8")
    idx37, idx38 = tmp_path / "r37.gbaidx", tmp_path / "r38.gbaidx"
    build_position_index(ref37, idx37)
    build_position_index(ref38, idx38)
    kwargs = dict(infer_coordinates=True, min_evaluable=100, sample_size=200)
    for refs in ((ref37, ref38), (idx37, idx38)):  # table scan and index report the same split
        result = GenomeBuildAgent().detect(summary, grch37_reference=refs[0], grch38_reference=refs[1], **kwargs)
        assert "GRCh37 reference skipped 1 row(s) with no variant ID (not malformed; unusable for ID lookups)." in result.warnings
        assert "GRCh37 reference ignored 1 malformed row(s)." in result.warnings
        assert "GRCh38 reference skipped 1 row(s) with no variant ID (not malformed; unusable for ID lookups)." in result.warnings
        assert not any("GRCh38 reference ignored" in w for w in result.warnings)
        assert result.genome_build == "GRCh37"


def test_legacy_index_counts_are_reported_as_unknown(tmp_path):
    ref = _table(tmp_path / "r.tsv", ["rs1\t1\t100", "\t1\t200"])
    idx = tmp_path / "r.gbaidx"
    build_position_index(ref, idx)
    with open_reference(idx) as indexed:
        indexed.header["counts"].pop("skipped_no_variant_id_rows")  # what an index built before this change holds
        indexed.header["counts"]["malformed_rows"] = 1
        result = indexed.lookup({"rs1"}, set())
    assert result.skipped_no_variant_id_rows is None and result.malformed_rows == 1
