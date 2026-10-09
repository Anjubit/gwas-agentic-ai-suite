"""Gzip outputs are byte-reproducible (gwas-agentic-ai Howard reproducibility finding, 2026-10-06).

Before this fix the gzip header embedded the write time (MTIME) and the run-specific file name (FNAME), so
content-identical H1 tables from two runs had different SHA256 values.
"""

from __future__ import annotations

import gzip
import hashlib
import time

import pandas as pd

from gwas_pipeline.io import write_gzip_tsv, write_table

FRAME = pd.DataFrame({"snp_id": ["rs1", "rs2"], "beta": ["0.1", None], "pvalue": ["1e-8", "0.5"]})


def _sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_identical_tables_from_different_runs_have_identical_bytes(tmp_path):
    first = tmp_path / "run-a-canonical-grch37.harmonized.tsv.gz"
    second = tmp_path / "run-b-canonical-grch37.harmonized.tsv.gz"
    write_table(first, FRAME, list(FRAME.columns))
    time.sleep(1.1)  # a different wall-clock second must not change the bytes
    write_table(second, FRAME, list(FRAME.columns))
    assert _sha(first) == _sha(second)


def test_gzip_header_has_no_timestamp_and_no_file_name(tmp_path):
    path = tmp_path / "named-output.review.dbsnp_mismatch.tsv.gz"
    write_gzip_tsv(path, FRAME)
    header = path.read_bytes()[:10]
    assert header[:3] == b"\x1f\x8b\x08"
    assert header[3] & 0x08 == 0  # FNAME flag not set
    assert header[4:8] == b"\x00\x00\x00\x00"  # MTIME = 0
    assert b"named-output" not in path.read_bytes()


def test_content_is_unchanged_by_the_writer(tmp_path):
    gz, plain = tmp_path / "t.tsv.gz", tmp_path / "t.tsv"
    write_table(gz, FRAME, list(FRAME.columns))
    write_table(plain, FRAME, list(FRAME.columns))
    with gzip.open(gz, "rt", encoding="utf-8", newline="") as handle:
        assert handle.read() == plain.read_text(encoding="utf-8") == "snp_id\tbeta\tpvalue\nrs1\t0.1\t1e-8\nrs2\tNA\t0.5\n"


def test_review_tables_keep_empty_missing_values(tmp_path):
    path = tmp_path / "r.tsv.gz"
    write_gzip_tsv(path, FRAME)  # review tables never used na_rep: missing stays empty, as before
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        assert handle.read().splitlines()[2] == "rs2\t\t0.5"
