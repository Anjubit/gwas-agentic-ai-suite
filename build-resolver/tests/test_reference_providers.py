from __future__ import annotations

import gzip
import sqlite3
from pathlib import Path

import pytest

from gwas_build_agent.agent import GenomeBuildAgent
from gwas_build_agent.exceptions import ReferenceError
from gwas_build_agent.reference import (
    TabularReferenceProvider,
    detect_reference_format,
    normalize_chrom,
    open_reference,
)


def _write_reference(
    path: Path,
    *,
    build: str,
    n: int = 12,
    real_header: bool = False,
    malformed: bool = False,
) -> Path:
    offset = 100_000 if build == "37" else 200_000
    if real_header:
        lines = ["SNPID\trsID\tCHR\tPOS\tNEA\tEA"]
        lines.extend(
            f"1:{offset + i}:A:G\trs{i}\tchr1\t{offset + i}\tA\tG"
            for i in range(1, n + 1)
        )
    else:
        lines = ["variant_id\tchromosome\tposition"]
        lines.extend(
            f"rs{i}\tchr1\t{offset + i}" for i in range(1, n + 1)
        )
    if malformed:
        lines.insert(2, "broken\trow")
        lines.insert(4, "rs_bad\tnot-a-chromosome\tnot-a-position")
    content = "\n".join(lines) + "\n"
    if path.name.endswith((".gz", ".bgz")):
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            handle.write(content)
    else:
        path.write_text(content, encoding="utf-8")
    return path


def _write_summary(path: Path, *, build: str, n: int = 10) -> Path:
    offset = 100_000 if build == "37" else 200_000
    lines = ["variant_id\tchromosome\tbase_pair_location"]
    lines.extend(f"rs{i}\t1\t{offset + i}" for i in range(1, n + 1))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


@pytest.mark.parametrize("suffix", [".tsv", ".txt", ".tsv.gz", ".txt.gz"])
def test_supported_raw_reference_formats(tmp_path: Path, suffix: str):
    path = _write_reference(tmp_path / f"reference{suffix}", build="37")
    assert detect_reference_format(path) == "raw_table"
    with open_reference(path) as provider:
        result = provider.lookup({"rs1", "rs2"}, set())
    assert result.provider_type == "raw_table"
    assert result.id_coordinates["rs1"] == {("1", 100_001)}
    assert result.id_coordinates["rs2"] == {("1", 100_002)}


def test_real_style_header_prefers_rsid_over_snpid(tmp_path: Path):
    path = _write_reference(
        tmp_path / "real_reference.txt.gz",
        build="37",
        real_header=True,
    )
    with TabularReferenceProvider(path) as provider:
        result = provider.lookup({"rs1"}, set())
    assert result.id_coordinates["rs1"] == {("1", 100_001)}
    assert "1:100001:a:g" not in result.id_coordinates


def test_sqlite_reference_provider(reference_pair):
    db37, _ = reference_pair
    assert detect_reference_format(db37) == "sqlite"
    with open_reference(db37) as provider:
        result = provider.lookup({"rs1"}, {("1", 100_001)})
    assert result.provider_type == "sqlite"
    assert result.id_coordinates["rs1"] == {("1", 100_001)}
    assert ("1", 100_001) in result.coordinates_found


def test_invalid_sqlite_returns_structured_error(tmp_path: Path):
    bad = tmp_path / "invalid.sqlite"
    bad.write_text("this is a table, not SQLite\n", encoding="utf-8")
    summary = _write_summary(tmp_path / "mystery.tsv", build="37")
    good = _write_reference(tmp_path / "grch38.tsv", build="38")
    result = GenomeBuildAgent().detect(
        summary,
        infer_coordinates=True,
        grch37_reference=bad,
        grch38_reference=good,
        min_evaluable=5,
    )
    assert result.status == "ERROR"
    assert result.method == "reference_loading"
    assert any("Invalid SQLite reference" in warning for warning in result.warnings)


def test_sqlite_with_invalid_schema_is_rejected(tmp_path: Path):
    bad = tmp_path / "wrong-schema.sqlite"
    connection = sqlite3.connect(bad)
    connection.execute("CREATE TABLE something_else (value TEXT)")
    connection.commit()
    connection.close()
    with pytest.raises(ReferenceError, match="required columns"):
        open_reference(bad)


def test_corrupt_gzip_returns_structured_error(tmp_path: Path):
    bad = tmp_path / "corrupt.txt.gz"
    bad.write_bytes(b"\x1f\x8bnot-a-valid-gzip-stream")
    summary = _write_summary(tmp_path / "mystery.tsv", build="37")
    good = _write_reference(tmp_path / "grch38.tsv", build="38")
    result = GenomeBuildAgent().detect(
        summary,
        infer_coordinates=True,
        grch37_reference=bad,
        grch38_reference=good,
        min_evaluable=5,
    )
    assert result.status == "ERROR"
    assert any(
        "corrupt" in warning.lower() or "gzip" in warning.lower()
        for warning in result.warnings
    )


def test_missing_required_reference_columns(tmp_path: Path):
    bad = tmp_path / "missing-columns.tsv"
    bad.write_text("rsID\tCHR\nrs1\t1\n", encoding="utf-8")
    summary = _write_summary(tmp_path / "mystery.tsv", build="37")
    good = _write_reference(tmp_path / "grch38.tsv", build="38")
    result = GenomeBuildAgent().detect(
        summary,
        infer_coordinates=True,
        grch37_reference=bad,
        grch38_reference=good,
        min_evaluable=5,
    )
    assert result.status == "ERROR"
    assert any("required position column" in warning for warning in result.warnings)


def test_malformed_reference_rows_are_ignored_and_reported(tmp_path: Path):
    ref37 = _write_reference(
        tmp_path / "grch37.txt",
        build="37",
        malformed=True,
    )
    ref38 = _write_reference(tmp_path / "grch38.txt", build="38")
    summary = _write_summary(tmp_path / "mystery.tsv", build="37")
    result = GenomeBuildAgent().detect(
        summary,
        infer_coordinates=True,
        grch37_reference=ref37,
        grch38_reference=ref38,
        min_evaluable=5,
    )
    assert result.status == "BUILD_INFERRED"
    assert result.genome_build == "GRCh37"
    assert result.diagnostics["references"]["GRCh37"]["malformed_rows"] == 2
    assert any("ignored 2 malformed" in warning for warning in result.warnings)


def test_chromosome_normalization():
    assert normalize_chrom("1") == "1"
    assert normalize_chrom("chr1") == "1"
    assert normalize_chrom("chrX") == "X"
    assert normalize_chrom("Y") == "Y"
    assert normalize_chrom("M") == "MT"
    assert normalize_chrom("chrMT") == "MT"


def test_clear_grch37_inference_from_raw_references(tmp_path: Path):
    summary = _write_summary(tmp_path / "mystery.tsv", build="37")
    ref37 = _write_reference(
        tmp_path / "grch37_1kg.txt.gz",
        build="37",
        real_header=True,
    )
    ref38 = _write_reference(
        tmp_path / "grch38_1kg.txt.gz",
        build="38",
        real_header=True,
    )
    result = GenomeBuildAgent().detect(
        summary,
        infer_coordinates=True,
        grch37_reference=ref37,
        grch38_reference=ref38,
        sample_size=10,
        min_evaluable=10,
    )
    assert result.status == "BUILD_INFERRED"
    assert result.genome_build == "GRCh37"
    assert result.diagnostics["grch37_matches"] == 10
    assert result.diagnostics["grch38_matches"] == 0


def test_clear_grch38_inference_from_raw_references(tmp_path: Path):
    summary = _write_summary(tmp_path / "mystery.tsv", build="38")
    ref37 = _write_reference(tmp_path / "grch37.tsv", build="37")
    ref38 = _write_reference(tmp_path / "grch38.tsv", build="38")
    result = GenomeBuildAgent().detect(
        summary,
        infer_coordinates=True,
        grch37_reference=ref37,
        grch38_reference=ref38,
        min_evaluable=5,
    )
    assert result.status == "BUILD_INFERRED"
    assert result.genome_build == "GRCh38"


def test_similar_adequate_rates_are_ambiguous(tmp_path: Path):
    summary = _write_summary(tmp_path / "mystery.tsv", build="37")
    ref37 = _write_reference(tmp_path / "reference_a.tsv", build="37")
    ref38 = _write_reference(tmp_path / "reference_b.tsv", build="37")
    result = GenomeBuildAgent().detect(
        summary,
        infer_coordinates=True,
        grch37_reference=ref37,
        grch38_reference=ref38,
        min_evaluable=5,
    )
    assert result.status == "AMBIGUOUS"
    assert result.genome_build == "AMBIGUOUS"
    assert result.diagnostics["grch37_match_rate"] == 1.0
    assert result.diagnostics["grch38_match_rate"] == 1.0


def test_missing_reference_path_is_structured_error(tmp_path: Path):
    summary = _write_summary(tmp_path / "mystery.tsv", build="37")
    good = _write_reference(tmp_path / "grch38.tsv", build="38")
    result = GenomeBuildAgent().detect(
        summary,
        infer_coordinates=True,
        grch37_reference=tmp_path / "missing.tsv",
        grch38_reference=good,
        min_evaluable=5,
    )
    assert result.status == "ERROR"
    assert any("Reference file not found" in warning for warning in result.warnings)


def test_empty_reference_is_structured_error(tmp_path: Path):
    empty = tmp_path / "empty.tsv"
    empty.write_text("", encoding="utf-8")
    summary = _write_summary(tmp_path / "mystery.tsv", build="37")
    good = _write_reference(tmp_path / "grch38.tsv", build="38")
    result = GenomeBuildAgent().detect(
        summary,
        infer_coordinates=True,
        grch37_reference=empty,
        grch38_reference=good,
        min_evaluable=5,
    )
    assert result.status == "ERROR"
    assert any("empty" in warning.lower() for warning in result.warnings)


def test_unsupported_reference_format_is_structured_error(tmp_path: Path):
    unsupported = tmp_path / "reference.csv"
    unsupported.write_text("rsid,chr,pos\nrs1,1,100001\n", encoding="utf-8")
    summary = _write_summary(tmp_path / "mystery.tsv", build="37")
    good = _write_reference(tmp_path / "grch38.tsv", build="38")
    result = GenomeBuildAgent().detect(
        summary,
        infer_coordinates=True,
        grch37_reference=unsupported,
        grch38_reference=good,
        min_evaluable=5,
    )
    assert result.status == "ERROR"
    assert any("Unsupported reference format" in warning for warning in result.warnings)


def test_explicit_metadata_priority_skips_reference_loading(tmp_path: Path):
    summary = _write_summary(tmp_path / "mystery.tsv", build="37")
    metadata = tmp_path / "mystery.tsv-meta.yaml"
    metadata.write_text("genome_assembly: GRCh38\n", encoding="utf-8")
    result = GenomeBuildAgent().detect(
        summary,
        metadata_path=metadata,
        infer_coordinates=True,
        grch37_reference=tmp_path / "missing37.tsv",
        grch38_reference=tmp_path / "missing38.tsv",
    )
    assert result.status == "BUILD_DETECTED"
    assert result.genome_build == "GRCh38"
    assert result.method == "metadata"


def test_coordinate_inference_does_not_run_unless_requested(tmp_path: Path):
    summary = _write_summary(tmp_path / "mystery.tsv", build="37")
    result = GenomeBuildAgent().detect(
        summary,
        grch37_reference=tmp_path / "missing37.tsv",
        grch38_reference=tmp_path / "missing38.tsv",
    )
    assert result.status == "UNKNOWN"
    assert result.method == "none"


def test_filename_behavior_remains_unchanged_without_inference(tmp_path: Path):
    summary = _write_summary(tmp_path / "cohort-Build37.tsv", build="38")
    result = GenomeBuildAgent().detect(summary)
    assert result.status == "BUILD_DETECTED"
    assert result.genome_build == "GRCh37"
    assert result.method == "filename"
    assert result.confidence == "LOW"
